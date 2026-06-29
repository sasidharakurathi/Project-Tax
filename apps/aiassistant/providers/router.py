"""
Provider router — selects the active AI provider for a user.

Currently implements Gemini. Future providers (OpenAI, Anthropic, Groq,
OpenRouter, Ollama) plug in here without touching any other code.
"""
from __future__ import annotations

import logging

from apps.aiassistant.providers.base import AbstractProvider, ProviderResponse

logger = logging.getLogger(__name__)

_DEGRADED_RESPONSE = (
    "No AI provider is configured. Go to AI Settings (/ai/settings/) and add "
    "your Gemini API key to enable the assistant."
)


def get_provider(user) -> AbstractProvider | None:
    """
    Returns an initialised provider for the user, or None if not configured.
    Lazy import of provider implementations to keep startup fast.
    """
    try:
        from apps.aiassistant.models import APICredential, AIProvider

        cred = APICredential.objects.get(user=user, is_active=True)
        api_key = cred.get_api_key()
        if not api_key:
            return None

        if cred.provider == AIProvider.GEMINI:
            from apps.aiassistant.providers.gemini import GeminiProvider
            return GeminiProvider(api_key=api_key)

        # Future providers:
        # if cred.provider == AIProvider.OPENAI:
        #     from apps.aiassistant.providers.openai import OpenAIProvider
        #     return OpenAIProvider(api_key=api_key)

        return None
    except Exception:
        return None


def degraded_response(reason: str = "") -> ProviderResponse:
    msg = _DEGRADED_RESPONSE if not reason else reason
    return ProviderResponse(content=msg, is_degraded=True, error="no_provider")
