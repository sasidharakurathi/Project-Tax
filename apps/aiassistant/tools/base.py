"""
Tool system base classes.

A tool is a Python function the AI can call to get real data from the DB.
Tools are registered in registry.py and exposed to the provider as JSON schema.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ToolResult:
    data: Any
    summary: str
    error: str | None = None

    @property
    def is_error(self) -> bool:
        return self.error is not None

    def to_dict(self) -> dict:
        return {"summary": self.summary, "data": self.data, "error": self.error}
