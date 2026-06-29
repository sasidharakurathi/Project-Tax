"""
Provider abstraction layer.

All AI providers implement AbstractProvider. The router selects the active
provider based on user credentials. Adding a new provider (OpenAI, Anthropic,
Groq, Ollama) requires only implementing this interface and registering in router.py.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict


@dataclass
class ProviderResponse:
    content: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    model_used: str = ""
    is_degraded: bool = False
    error: str | None = None

    @property
    def has_tool_calls(self) -> bool:
        return bool(self.tool_calls)

    @property
    def is_error(self) -> bool:
        return self.error is not None


class AbstractProvider(ABC):
    @abstractmethod
    def chat(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        model_id: str | None = None,
        system_prompt: str | None = None,
    ) -> ProviderResponse: ...

    @abstractmethod
    def validate_key(self) -> bool: ...

    @property
    @abstractmethod
    def provider_name(self) -> str: ...
