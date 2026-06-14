"""Thin helper to write :class:`AuditLog` rows from anywhere in the app."""
from __future__ import annotations

from typing import Any

from apps.core.middleware import get_current_actor, get_current_ip
from apps.core.models import AuditLog


def record(
    action: str,
    summary: str,
    *,
    target: Any = None,
    metadata: dict[str, Any] | None = None,
) -> AuditLog:
    """Persist an audit entry, inferring actor/IP from the current request."""
    target_type = ""
    target_id = ""
    if target is not None:
        target_type = type(target).__name__
        target_id = str(getattr(target, "pk", "") or "")

    actor = get_current_actor()
    if actor is not None and not getattr(actor, "is_authenticated", False):
        actor = None

    return AuditLog.objects.create(
        actor=actor,
        action=action,
        target_type=target_type,
        target_id=target_id,
        summary=summary[:255],
        metadata=metadata or {},
        ip_address=get_current_ip(),
    )
