"""
Central tool registry.

All tools register themselves here. The registry exposes:
- get_schema(): JSON schema list passed to the AI provider
- execute(name, user, **kwargs): executes a tool by name

Import this module to trigger registration of all tools:
    from apps.aiassistant.tools import registry  # noqa: F401
"""
from __future__ import annotations

import logging
from typing import Callable

from apps.aiassistant.tools.base import ToolResult

logger = logging.getLogger(__name__)


class _ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, dict] = {}
        self._handlers: dict[str, Callable] = {}

    def register(
        self,
        name: str,
        description: str,
        parameters: dict,
        handler: Callable,
    ) -> None:
        self._tools[name] = {
            "name": name,
            "description": description,
            "parameters": parameters,
        }
        self._handlers[name] = handler

    def get_schema(self) -> list[dict]:
        return list(self._tools.values())

    def execute(self, name: str, user, **kwargs) -> ToolResult:
        handler = self._handlers.get(name)
        if not handler:
            return ToolResult(data=None, summary="", error=f"Unknown tool: {name}")
        try:
            return handler(user=user, **kwargs)
        except Exception as exc:
            logger.exception("Tool %s failed", name)
            return ToolResult(data=None, summary="", error=str(exc))

    @property
    def tool_names(self) -> list[str]:
        return list(self._tools.keys())


registry = _ToolRegistry()


def tool(name: str, description: str, parameters: dict):
    """Decorator to register a function as a tool."""
    def decorator(fn: Callable) -> Callable:
        registry.register(name=name, description=description, parameters=parameters, handler=fn)
        return fn
    return decorator


# ---- Import all tool modules to trigger registration ----
from apps.aiassistant.tools import income      # noqa: E402, F401
from apps.aiassistant.tools import deductions  # noqa: E402, F401
from apps.aiassistant.tools import tax         # noqa: E402, F401
from apps.aiassistant.tools import transactions  # noqa: E402, F401
from apps.aiassistant.tools import documents   # noqa: E402, F401
