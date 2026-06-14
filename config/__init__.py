from __future__ import annotations

# Ensure Celery app is loaded when Django starts so shared_task uses it.
try:
    from .celery import app as celery_app

    __all__ = ("celery_app",)
except Exception:  # pragma: no cover - celery optional in some contexts
    __all__ = ()
