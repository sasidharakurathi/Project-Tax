"""
AI Assistant bounded context — Phase 3.

Stores provider credentials (encrypted), per-model rate limit state,
and conversation history.
"""
from __future__ import annotations

import base64
import hashlib
from datetime import date, datetime, timezone

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


def _fernet() -> Fernet:
    key = getattr(settings, "FIELD_ENCRYPTION_KEY", "")
    if key:
        raw = key.encode() if isinstance(key, str) else key
        if len(raw) == 44:
            return Fernet(raw)
    digest = hashlib.sha256(settings.SECRET_KEY.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


class AIProvider(models.TextChoices):
    GEMINI = "gemini", "Google Gemini"
    OPENAI = "openai", "OpenAI"
    ANTHROPIC = "anthropic", "Anthropic"
    GROQ = "groq", "Groq"
    OPENROUTER = "openrouter", "OpenRouter"
    OLLAMA = "ollama", "Ollama (Local)"


class APICredential(TimeStampedModel):
    """Encrypted API key + provider preference per user."""

    user = models.OneToOneField(
        "accounts.User", on_delete=models.CASCADE, related_name="ai_credential"
    )
    provider = models.CharField(
        max_length=20, choices=AIProvider.choices, default=AIProvider.GEMINI
    )
    _api_key = models.TextField("api key (encrypted)", blank=True, db_column="api_key")
    model_override = models.CharField(
        max_length=100,
        blank=True,
        help_text="Leave blank for auto-selection. E.g. gemma-4-31b-it",
    )
    is_active = models.BooleanField(default=True)
    last_validated_at = models.DateTimeField(null=True, blank=True)
    validated_ok = models.BooleanField(default=False)

    class Meta:
        verbose_name = "API credential"

    def __str__(self) -> str:
        return f"{self.user.email} — {self.get_provider_display()}"

    def set_api_key(self, raw_key: str) -> None:
        self._api_key = _fernet().encrypt(raw_key.encode()).decode()

    def get_api_key(self) -> str:
        if not self._api_key:
            return ""
        try:
            return _fernet().decrypt(self._api_key.encode()).decode()
        except (InvalidToken, Exception):
            return ""

    @property
    def has_key(self) -> bool:
        return bool(self._api_key)

    @property
    def status_label(self) -> str:
        if not self.has_key:
            return "not_configured"
        if self.validated_ok:
            return "active"
        return "unvalidated"


class RateLimitState(models.Model):
    """Per-model rate limit counters. Updated atomically on every API call."""

    model_id = models.CharField(max_length=100, unique=True)
    requests_this_minute = models.PositiveIntegerField(default=0)
    minute_window_start = models.DateTimeField()
    requests_today = models.PositiveIntegerField(default=0)
    day_window_start = models.DateField()

    class Meta:
        verbose_name = "Rate limit state"

    def __str__(self) -> str:
        return f"{self.model_id}: {self.requests_this_minute}/min {self.requests_today}/day"


class Conversation(TimeStampedModel):
    """One chat session. New conversation created per page visit or explicit 'New chat'."""

    user = models.ForeignKey(
        "accounts.User", on_delete=models.CASCADE, related_name="ai_conversations"
    )
    financial_year = models.CharField(max_length=9, blank=True)
    title = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self) -> str:
        return f"{self.user.email} — {self.created_at:%Y-%m-%d %H:%M}"

    def auto_title(self) -> str:
        first = self.messages.filter(role="user").first()
        if first:
            return first.content[:60]
        return f"Conversation {self.pk}"


class Message(TimeStampedModel):
    """One turn in a conversation."""

    ROLE_USER = "user"
    ROLE_ASSISTANT = "assistant"
    ROLE_TOOL = "tool"

    ROLE_CHOICES = [
        (ROLE_USER, "User"),
        (ROLE_ASSISTANT, "Assistant"),
        (ROLE_TOOL, "Tool"),
    ]

    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="messages"
    )
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    content = models.TextField()
    tool_calls = models.JSONField(null=True, blank=True)
    tool_results = models.JSONField(null=True, blank=True)
    model_used = models.CharField(max_length=100, blank=True)
    page_context = models.CharField(max_length=300, blank=True)
    is_error = models.BooleanField(default=False)

    class Meta:
        ordering = ("created_at",)

    def __str__(self) -> str:
        return f"[{self.role}] {self.content[:60]}"
