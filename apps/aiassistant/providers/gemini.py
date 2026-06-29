"""
Google Gemini provider — uses gemma-4-31b-it (primary) and gemma-4-26b-a4b-it (secondary).

Rate limiting is handled by RateLimiter before this class is called.
This class handles: API calls, tool calling loop, error classification,
and exponential backoff on transient errors.
"""
from __future__ import annotations

import logging
import re
import time
import random

import google.generativeai as genai
from google.generativeai.types import HarmBlockThreshold, HarmCategory

from apps.aiassistant.providers.base import AbstractProvider, ProviderResponse, ToolCall
from apps.aiassistant.rate_limiter import RateLimiter, RateLimitExceeded

logger = logging.getLogger(__name__)

# Reasoning block openers — if the response starts with these it's chain-of-thought
_REASONING_OPENER = re.compile(
    r"^(?:The user|This question|This request|This query|The task|The query|"
    r"Looking at|Analyzing|Analysing|Based on the|Expert Indian|Capabilities|"
    r"Okay,? so|Let me|I need to|First,? let|The system prompt|"
    r"I'll analyze|I'll analyse|I should)",
    re.IGNORECASE,
)

# Where reasoning ends and the actual answer begins
_REASON_TO_ANSWER = re.compile(
    r"[.!?]\s*(?="
    r"I (?:am|can|will|have|help)|"
    r"Here(?:'s| is| are)|"
    r"You (?:can|have|are|may)|"
    r"Your |"
    r"As |"
    r"(?:#{1,3} )|"   # Markdown headings
    r"(?:\d+\.\s)"    # Numbered list start
    r")",
)


def _strip_reasoning(text: str) -> str:
    """Remove leading chain-of-thought reasoning that Gemma thinking models emit as plain text."""
    if not text:
        return text
    first_line = text.split("\n")[0].strip()
    if not _REASONING_OPENER.match(first_line):
        return text
    m = _REASON_TO_ANSWER.search(text)
    if m:
        return text[m.end():].strip()
    # Fallback: drop everything until the first non-indented, non-bullet line
    for i, line in enumerate(text.splitlines()):
        if i == 0:
            continue
        stripped = line.strip()
        if stripped and not line.startswith("  ") and not stripped.startswith("*"):
            lower = stripped.lower()
            if not _REASONING_OPENER.match(lower):
                return "\n".join(text.splitlines()[i:]).strip()
    return text


_SAFETY_SETTINGS = {
    HarmCategory.HARM_CATEGORY_HARASSMENT: HarmBlockThreshold.BLOCK_NONE,
    HarmCategory.HARM_CATEGORY_HATE_SPEECH: HarmBlockThreshold.BLOCK_NONE,
    HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT: HarmBlockThreshold.BLOCK_NONE,
    HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT: HarmBlockThreshold.BLOCK_NONE,
}

_MAX_RETRIES = 5
_BACKOFF_BASE = 1.0  # seconds


def _backoff(attempt: int) -> float:
    """Exponential backoff with jitter: 1s, 2s, 4s, 8s, 16s + ±0.5s jitter."""
    return min(60.0, _BACKOFF_BASE * (2 ** attempt)) + random.uniform(-0.5, 0.5)


class GeminiProvider(AbstractProvider):
    """Gemini API provider with automatic model rotation and retry."""

    def __init__(self, api_key: str):
        self._api_key = api_key
        genai.configure(api_key=api_key)
        self._rate_limiter = RateLimiter()

    @property
    def provider_name(self) -> str:
        return "gemini"

    def validate_key(self) -> bool:
        try:
            genai.configure(api_key=self._api_key)
            models = list(genai.list_models())
            return len(models) > 0
        except Exception as exc:
            logger.warning("Gemini key validation failed: %s", exc)
            return False

    def chat(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        model_id: str | None = None,
        system_prompt: str | None = None,
    ) -> ProviderResponse:
        for attempt in range(_MAX_RETRIES):
            try:
                selected_model = model_id or self._rate_limiter.acquire()
            except RateLimitExceeded as exc:
                return ProviderResponse(
                    content=(
                        f"Rate limit reached. Both models are at capacity. "
                        f"Please try again in {exc.retry_after} seconds."
                    ),
                    is_degraded=True,
                    error="rate_limit",
                )

            try:
                response = self._call(selected_model, messages, tools, system_prompt)
                return response
            except Exception as exc:
                err_str = str(exc).lower()
                if "429" in err_str or "resource_exhausted" in err_str:
                    wait = _backoff(attempt)
                    logger.warning(
                        "Gemini 429 on %s (attempt %d/%d), retrying in %.1fs",
                        selected_model, attempt + 1, _MAX_RETRIES, wait,
                    )
                    time.sleep(wait)
                    continue
                elif "401" in err_str or "api_key" in err_str or "invalid" in err_str:
                    return ProviderResponse(
                        content="Your Gemini API key appears to be invalid. Please update it in AI Settings.",
                        is_degraded=True,
                        error="invalid_key",
                    )
                else:
                    logger.exception("Gemini API error on %s", selected_model)
                    if attempt < _MAX_RETRIES - 1:
                        time.sleep(_backoff(attempt))
                        continue
                    return ProviderResponse(
                        content="The AI service encountered an error. Please try again.",
                        is_degraded=True,
                        error=str(exc),
                    )

        return ProviderResponse(
            content="Maximum retries exceeded. Please try again in a minute.",
            is_degraded=True,
            error="max_retries",
        )

    def _call(
        self,
        model_id: str,
        messages: list[dict],
        tools: list[dict] | None,
        system_prompt: str | None,
    ) -> ProviderResponse:
        gemini_tools = self._build_tools(tools) if tools else None
        model = genai.GenerativeModel(
            model_name=model_id,
            system_instruction=system_prompt or "",
            safety_settings=_SAFETY_SETTINGS,
        )

        history = self._convert_history(messages[:-1])
        last_content = messages[-1]["content"]

        chat = model.start_chat(history=history)

        send_kwargs: dict = {}
        if gemini_tools:
            send_kwargs["tools"] = gemini_tools

        response = chat.send_message(last_content, **send_kwargs)

        # Handle tool calling loop (max 5 tool rounds to prevent infinite loops)
        tool_calls_made: list[ToolCall] = []
        for _ in range(5):
            fc_parts = [
                part for part in response.candidates[0].content.parts
                if hasattr(part, "function_call") and part.function_call.name
            ]
            if not fc_parts:
                break

            # Collect all tool calls in this round
            tool_responses = []
            for part in fc_parts:
                fc = part.function_call
                tc = ToolCall(id=fc.name, name=fc.name, arguments=dict(fc.args))
                tool_calls_made.append(tc)
                # Caller (ChatService) will inject tool results — here we return
                # the tool calls and let ChatService execute + re-call
                # For simplicity in this direct path, return early with tool_calls
            return ProviderResponse(
                content="",
                tool_calls=tool_calls_made,
                model_used=model_id,
            )

        # Extract text response — skip thought/reasoning parts (thinking models)
        text = ""
        for part in response.candidates[0].content.parts:
            if getattr(part, "thought", False):
                continue
            if hasattr(part, "text") and part.text:
                text += part.text

        return ProviderResponse(content=_strip_reasoning(text.strip()), model_used=model_id)

    def chat_with_tool_results(
        self,
        model_id: str,
        original_messages: list[dict],
        tool_calls: list[ToolCall],
        tool_results: list[dict],
        system_prompt: str | None = None,
        tools: list[dict] | None = None,
    ) -> ProviderResponse:
        """Continue conversation after tool execution."""
        import google.generativeai as genai

        model = genai.GenerativeModel(
            model_name=model_id,
            system_instruction=system_prompt or "",
            safety_settings=_SAFETY_SETTINGS,
        )
        gemini_tools = self._build_tools(tools) if tools else None
        history = self._convert_history(original_messages[:-1])
        chat = model.start_chat(history=history)

        send_kwargs: dict = {}
        if gemini_tools:
            send_kwargs["tools"] = gemini_tools

        # Send the original user message
        chat.send_message(original_messages[-1]["content"], **send_kwargs)

        # Send tool results back
        tool_response_parts = [
            genai.protos.Part(
                function_response=genai.protos.FunctionResponse(
                    name=tc.name,
                    response={"result": tr["result"]},
                )
            )
            for tc, tr in zip(tool_calls, tool_results)
        ]
        response = chat.send_message(
            genai.protos.Content(parts=tool_response_parts, role="user")
        )

        text = ""
        for part in response.candidates[0].content.parts:
            if getattr(part, "thought", False):
                continue
            if hasattr(part, "text") and part.text:
                text += part.text

        return ProviderResponse(content=_strip_reasoning(text.strip()), model_used=model_id)

    @staticmethod
    def _convert_history(messages: list[dict]) -> list[dict]:
        """Convert message dicts to Gemini history format."""
        history = []
        for msg in messages:
            role = "model" if msg["role"] == "assistant" else "user"
            history.append({"role": role, "parts": [msg["content"]]})
        return history

    @staticmethod
    def _build_tools(tools: list[dict]) -> list:
        """Convert our tool schema to Gemini FunctionDeclaration format."""
        declarations = []
        for t in tools:
            params = t.get("parameters", {})
            declarations.append(
                genai.protos.FunctionDeclaration(
                    name=t["name"],
                    description=t["description"],
                    parameters=genai.protos.Schema(
                        type=genai.protos.Type.OBJECT,
                        properties={
                            k: genai.protos.Schema(
                                type=_map_type(v.get("type", "string")),
                                description=v.get("description", ""),
                            )
                            for k, v in params.get("properties", {}).items()
                        },
                        required=params.get("required", []),
                    ),
                )
            )
        return [genai.protos.Tool(function_declarations=declarations)]


def _map_type(t: str) -> genai.protos.Type:
    return {
        "string": genai.protos.Type.STRING,
        "number": genai.protos.Type.NUMBER,
        "integer": genai.protos.Type.INTEGER,
        "boolean": genai.protos.Type.BOOLEAN,
        "array": genai.protos.Type.ARRAY,
        "object": genai.protos.Type.OBJECT,
    }.get(t, genai.protos.Type.STRING)
