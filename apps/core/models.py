"""
Shared base models and the audit log for TaxPilot AI.

Every domain entity inherits from :class:`TimeStampedModel` so we get
consistent ``created_at`` / ``updated_at`` and UUID primary keys (safer than
sequential ints for a financial product exposed over the web).
"""
from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


class TimeStampedModel(models.Model):
    """Abstract base: UUID PK + creation/modification timestamps."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True
        ordering = ("-created_at",)


class AuditLog(models.Model):
    """
    Append-only record of significant actions for compliance and forensics.

    Written via :func:`apps.core.services.audit.record` rather than directly,
    so the call sites stay terse and consistent.
    """

    class Action(models.TextChoices):
        CREATE = "create", "Create"
        UPDATE = "update", "Update"
        DELETE = "delete", "Delete"
        LOGIN = "login", "Login"
        UPLOAD = "upload", "Document upload"
        CALCULATE = "calculate", "Tax calculation"
        EXPORT = "export", "Report export"
        AI_QUERY = "ai_query", "AI assistant query"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_entries",
    )
    action = models.CharField(max_length=20, choices=Action.choices)
    # Generic target reference kept as strings to avoid cross-app coupling.
    target_type = models.CharField(max_length=100, blank=True)
    target_id = models.CharField(max_length=64, blank=True)
    summary = models.CharField(max_length=255)
    metadata = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ("-timestamp",)
        indexes = [
            models.Index(fields=["actor", "-timestamp"]),
            models.Index(fields=["action", "-timestamp"]),
        ]

    def __str__(self) -> str:
        return f"[{self.timestamp:%Y-%m-%d %H:%M}] {self.action}: {self.summary}"
