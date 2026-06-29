"""
ChatService — main AI orchestrator.

Flow for each user message:
1. Get or create Conversation
2. Classify query complexity
3. Get AI provider (or return degraded response)
4. Build system prompt (tax profile + page context + RAG context)
5. Send to provider with tool schemas
6. If provider returns tool_calls: execute them, send results back
7. Save messages to DB
8. Return final response
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

from django.utils import timezone

from apps.aiassistant import context as ctx_builder
from apps.aiassistant import routing
from apps.aiassistant.providers import router as provider_router
from apps.aiassistant.rag import retriever

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT_TEMPLATE = """\
CRITICAL — READ BEFORE DOING ANYTHING ELSE:
Never output your reasoning, thinking, or chain-of-thought. Never summarise \
the user's question, restate context from this prompt, or list bullet points \
of what you are about to do. Start your reply immediately with the answer itself. \
Any text before the actual answer makes the response unusable.

You are TaxPilot AI — an expert Indian tax assistant embedded inside TaxPilot, \
a personal tax management application. You help Indian individual taxpayers \
understand their finances, optimise their tax, and comply with Indian tax law.

{page_context}

CAPABILITIES:
- You have tools to query the user's real financial data (salary, investments, transactions, documents).
- You have access to Indian tax law knowledge (Income Tax Act, deduction limits, slab rates).
- Always use tools to fetch real data before answering financial questions.
- Always cite the section (e.g. Section 80C, Section 87A) when stating a tax rule.

RULES:
1. All monetary figures are in Indian Rupees (Rs. or INR).
2. Be concise and precise — this is a tax dashboard, not a chatbot.
3. When you do a regime comparison, show both regime taxes and the exact saving.
4. If data is missing, tell the user exactly what to add and where.
5. Do not give advice beyond Indian income tax — flag GST, FEMA, foreign income as specialist areas.
6. If a tool returns an error, explain it plainly to the user.

{rag_context}
"""


@dataclass
class ChatResponse:
    message: str
    conversation_id: int
    model_used: str
    is_degraded: bool = False
    tool_calls_made: list[str] | None = None


class ChatService:
    def send(
        self,
        user,
        message: str,
        conversation_id: int | None = None,
        current_url: str = "/",
        financial_year: str | None = None,
    ) -> ChatResponse:
        from apps.aiassistant.models import Conversation, Message
        from apps.aiassistant.tools.registry import registry

        # 1. Get or create conversation
        if conversation_id:
            try:
                conversation = Conversation.objects.get(pk=conversation_id, user=user)
            except Conversation.DoesNotExist:
                conversation = self._new_conversation(user, financial_year)
        else:
            conversation = self._new_conversation(user, financial_year)

        fy = conversation.financial_year or financial_year

        # 2. Save user message
        Message.objects.create(
            conversation=conversation,
            role=Message.ROLE_USER,
            content=message,
            page_context=current_url,
        )

        # 3. Get provider
        provider = provider_router.get_provider(user)
        if provider is None:
            degraded = provider_router.degraded_response()
            Message.objects.create(
                conversation=conversation,
                role=Message.ROLE_ASSISTANT,
                content=degraded.content,
                is_error=True,
            )
            return ChatResponse(
                message=degraded.content,
                conversation_id=conversation.pk,
                model_used="",
                is_degraded=True,
            )

        # 4. Build system prompt
        complexity = routing.classify(message)
        page_ctx = ctx_builder.build(current_url, fy)
        rag_ctx = retriever.retrieve(message) if retriever.is_available() else ""
        system_prompt = _SYSTEM_PROMPT_TEMPLATE.format(
            page_context=page_ctx,
            rag_context=rag_ctx,
        )

        # 5. Build message history (last 10 turns to stay within context)
        history = list(
            Message.objects.filter(
                conversation=conversation,
                role__in=[Message.ROLE_USER, Message.ROLE_ASSISTANT],
            ).order_by("-created_at")[:20]
        )
        history.reverse()
        messages = [{"role": m.role, "content": m.content} for m in history]

        # 6. Select tools based on complexity
        tools = registry.get_schema() if complexity == routing.QueryComplexity.COMPLEX else None

        # 7. Call provider
        response = provider.chat(
            messages=messages,
            tools=tools,
            system_prompt=system_prompt,
        )

        # 8. Handle tool calling
        tool_names_used: list[str] = []
        if response.has_tool_calls and not response.is_error:
            tool_results = []
            for tc in response.tool_calls:
                result = registry.execute(tc.name, user=user, **tc.arguments)
                tool_names_used.append(tc.name)
                tool_results.append({
                    "tool": tc.name,
                    "result": result.to_dict(),
                })

            # Save tool round
            Message.objects.create(
                conversation=conversation,
                role=Message.ROLE_TOOL,
                content="",
                tool_calls=[{"name": tc.name, "args": tc.arguments} for tc in response.tool_calls],
                tool_results=tool_results,
                model_used=response.model_used,
            )

            # Re-call provider with tool results
            if hasattr(provider, "chat_with_tool_results"):
                response = provider.chat_with_tool_results(
                    model_id=response.model_used,
                    original_messages=messages,
                    tool_calls=response.tool_calls,
                    tool_results=tool_results,
                    system_prompt=system_prompt,
                    tools=tools,
                )
            else:
                # Fallback: summarise tool results as text
                summary_parts = [r["result"]["summary"] for r in tool_results if r["result"].get("summary")]
                response.content = "\n\n".join(summary_parts) or response.content

        # 9. Save assistant message
        Message.objects.create(
            conversation=conversation,
            role=Message.ROLE_ASSISTANT,
            content=response.content,
            model_used=response.model_used,
            is_error=response.is_error,
            tool_calls=[{"name": tc.name} for tc in response.tool_calls] if response.tool_calls else None,
        )

        # 10. Auto-title conversation on first reply
        if not conversation.title:
            conversation.title = conversation.auto_title()
            conversation.save(update_fields=["title"])

        return ChatResponse(
            message=response.content,
            conversation_id=conversation.pk,
            model_used=response.model_used,
            is_degraded=response.is_degraded,
            tool_calls_made=tool_names_used or None,
        )

    @staticmethod
    def _new_conversation(user, financial_year: str | None) -> "Conversation":
        from apps.aiassistant.models import Conversation
        from apps.dashboard.services import current_financial_year

        fy = financial_year or current_financial_year()[0]
        return Conversation.objects.create(user=user, financial_year=fy)
