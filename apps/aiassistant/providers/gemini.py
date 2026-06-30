"""
Google Gemini provider — uses the new google-genai SDK (v2+).

response.text automatically strips thinking blocks, so no post-processing needed.
"""
from __future__ import annotations

import logging
import time
import random

from google import genai
from google.genai import types

from apps.aiassistant.providers.base import AbstractProvider, ProviderResponse, ToolCall
from apps.aiassistant.rate_limiter import RateLimiter, RateLimitExceeded

logger = logging.getLogger(__name__)

_SAFETY_OFF = [
    types.SafetySetting(category="HARM_CATEGORY_HARASSMENT",        threshold="OFF"),
    types.SafetySetting(category="HARM_CATEGORY_HATE_SPEECH",       threshold="OFF"),
    types.SafetySetting(category="HARM_CATEGORY_SEXUALLY_EXPLICIT", threshold="OFF"),
    types.SafetySetting(category="HARM_CATEGORY_DANGEROUS_CONTENT", threshold="OFF"),
]

_MAX_RETRIES = 5
_BACKOFF_BASE = 1.0


def _backoff(attempt: int) -> float:
    """Exponential backoff with jitter: 1s→2s→4s→8s→16s, ±0.5s."""
    return min(60.0, _BACKOFF_BASE * (2 ** attempt)) + random.uniform(-0.5, 0.5)


_AFC_DISABLED = types.AutomaticFunctionCallingConfig(disable=True)


def _make_config(
    system_prompt: str | None,
    tool: types.Tool | None,
) -> types.GenerateContentConfig:
    kwargs: dict = {
        "system_instruction": system_prompt or "",
        "safety_settings": _SAFETY_OFF,
        "automatic_function_calling": _AFC_DISABLED,
    }
    if tool:
        kwargs["tools"] = [tool]
    return types.GenerateContentConfig(**kwargs)


class GeminiProvider(AbstractProvider):
    """Gemini provider — two-model rotation, rate limiting, backoff."""

    def __init__(self, api_key: str):
        self._client = genai.Client(api_key=api_key)
        self._rate_limiter = RateLimiter()

    @property
    def provider_name(self) -> str:
        return "gemini"

    def validate_key(self) -> bool:
        try:
            next(iter(self._client.models.list()))
            return True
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
                selected = model_id or self._rate_limiter.acquire()
            except RateLimitExceeded as exc:
                return ProviderResponse(
                    content=(
                        f"Rate limit reached — both models are at capacity. "
                        f"Please try again in {exc.retry_after} seconds."
                    ),
                    is_degraded=True,
                    error="rate_limit",
                )

            try:
                return self._call(selected, messages, tools, system_prompt)
            except Exception as exc:
                err = str(exc).lower()
                exc_type = type(exc).__name__.lower()
                is_transient = (
                    "connecterror" in exc_type
                    or "connectionerror" in exc_type
                    or "timeout" in exc_type
                    or "10054" in err        # WinError: connection forcibly closed
                    or "10060" in err        # WinError: connection timed out
                    or "eof" in err
                )

                if "429" in err or "resource_exhausted" in err or "503" in err or "unavailable" in err:
                    wait = _backoff(attempt)
                    logger.warning(
                        "Gemini rate-limit on %s (attempt %d/%d), retrying in %.1fs",
                        selected, attempt + 1, _MAX_RETRIES, wait,
                    )
                    time.sleep(wait)
                elif "401" in err or "api_key" in err or "invalid" in err:
                    return ProviderResponse(
                        content="Your Gemini API key appears to be invalid. Please update it in AI Settings.",
                        is_degraded=True,
                        error="invalid_key",
                    )
                elif is_transient:
                    wait = _backoff(attempt)
                    logger.warning(
                        "Gemini transient network error on %s (attempt %d/%d), retrying in %.1fs: %s",
                        selected, attempt + 1, _MAX_RETRIES, wait, exc,
                    )
                    time.sleep(wait)
                else:
                    logger.exception("Gemini unexpected error on %s", selected)
                    if attempt < _MAX_RETRIES - 1:
                        time.sleep(_backoff(attempt))
                    else:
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
        tool_obj = _build_tool(tools) if tools else None
        config = _make_config(system_prompt, tool_obj)
        history = _to_contents(messages[:-1])

        chat = self._client.chats.create(model=model_id, config=config, history=history)
        response = chat.send_message(messages[-1]["content"])

        if response.function_calls:
            return ProviderResponse(
                content="",
                tool_calls=[
                    ToolCall(id=fc.name, name=fc.name, arguments=dict(fc.args))
                    for fc in response.function_calls
                ],
                model_used=model_id,
            )

        # response.text automatically strips thinking blocks
        return ProviderResponse(content=response.text or "", model_used=model_id)

    def chat_with_tool_results(
        self,
        model_id: str,
        original_messages: list[dict],
        tool_calls: list[ToolCall],
        tool_results: list[dict],
        system_prompt: str | None = None,
        tools: list[dict] | None = None,
    ) -> ProviderResponse:
        import json as _json

        # Do NOT pass tools here — this is a synthesis-only call.
        # We also avoid putting FunctionCall parts in the conversation history because
        # gemma-4-31b-it will pattern-match them and emit more function calls instead
        # of synthesising text. Instead we append the tool data as plain inline context
        # to the original user question.
        config = _make_config(system_prompt, None)

        context_parts = []
        for tc, tr in zip(tool_calls, tool_results):
            result = tr.get("result", {})
            if isinstance(result, dict):
                summary = result.get("summary", "")
                data = result.get("data")
                if data:
                    context_parts.append(
                        f"[Tool: {tc.name}]\n{summary}\n{_json.dumps(data)[:1200]}"
                    )
                else:
                    context_parts.append(f"[Tool: {tc.name}]\n{summary}")
            else:
                context_parts.append(f"[Tool: {tc.name}]\n{result}")

        tool_context = "\n\n".join(context_parts)
        augmented = (
            f"{original_messages[-1]['content']}\n\n[Tool data]\n{tool_context}"
        )

        history = _to_contents(original_messages[:-1])

        for attempt in range(_MAX_RETRIES):
            try:
                chat = self._client.chats.create(model=model_id, config=config, history=history)
                response = chat.send_message(augmented)
                if response.function_calls:
                    # Model still wants to call tools despite no tool config — fall back
                    # to returning the tool summary strings directly.
                    summaries = [
                        (tr.get("result") or {}).get("summary", "")
                        if isinstance(tr.get("result"), dict)
                        else str(tr.get("result", ""))
                        for tr in tool_results
                    ]
                    return ProviderResponse(
                        content="\n\n".join(s for s in summaries if s)
                        or "Could not generate a response. Please try again.",
                        model_used=model_id,
                    )
                return ProviderResponse(content=response.text or "", model_used=model_id)
            except Exception as exc:
                err = str(exc).lower()
                exc_type = type(exc).__name__.lower()
                is_transient = (
                    "connecterror" in exc_type
                    or "connectionerror" in exc_type
                    or "timeout" in exc_type
                    or "10054" in err
                    or "10060" in err
                    or "eof" in err
                )

                if "429" in err or "resource_exhausted" in err or "503" in err or "unavailable" in err:
                    wait = _backoff(attempt)
                    logger.warning(
                        "Gemini overloaded in tool_results (attempt %d/%d), retrying in %.1fs",
                        attempt + 1, _MAX_RETRIES, wait,
                    )
                    time.sleep(wait)
                elif "401" in err or "api_key" in err or "invalid" in err:
                    return ProviderResponse(
                        content="Your Gemini API key appears to be invalid. Please update it in AI Settings.",
                        is_degraded=True,
                        error="invalid_key",
                    )
                elif is_transient:
                    wait = _backoff(attempt)
                    logger.warning(
                        "Gemini transient error in tool_results (attempt %d/%d), retrying in %.1fs: %s",
                        attempt + 1, _MAX_RETRIES, wait, exc,
                    )
                    time.sleep(wait)
                else:
                    logger.exception("Gemini unexpected error in chat_with_tool_results")
                    if attempt < _MAX_RETRIES - 1:
                        time.sleep(_backoff(attempt))
                    else:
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


# ── Helpers ─────────────────────────────────────────────────────────────────

def _to_contents(messages: list[dict]) -> list[types.Content]:
    result = []
    for msg in messages:
        role = "model" if msg["role"] == "assistant" else "user"
        result.append(
            types.Content(role=role, parts=[types.Part.from_text(text=msg["content"])])
        )
    return result


def _build_tool(tools: list[dict]) -> types.Tool:
    declarations = []
    for t in tools:
        params = t.get("parameters", {})
        properties = {
            k: types.Schema(
                type=_map_type(v.get("type", "string")),
                description=v.get("description", ""),
            )
            for k, v in params.get("properties", {}).items()
        }
        declarations.append(
            types.FunctionDeclaration(
                name=t["name"],
                description=t["description"],
                parameters=types.Schema(
                    type="OBJECT",
                    properties=properties,
                    required=params.get("required", []),
                ),
            )
        )
    return types.Tool(function_declarations=declarations)


def _map_type(t: str) -> str:
    return {
        "string": "STRING",
        "number": "NUMBER",
        "integer": "INTEGER",
        "boolean": "BOOLEAN",
        "array": "ARRAY",
        "object": "OBJECT",
    }.get(t, "STRING")
