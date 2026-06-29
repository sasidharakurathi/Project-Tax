"""
Rate limiter for Gemini API (free tier).

Limits per model:
  RPM: 15  (requests per minute)
  RPD: 1500 (requests per day)
  TPM: Unlimited

Two models (primary + secondary) → effectively 30 RPM, 3000 RPD combined.
All state stored in DB so it survives server restarts and is thread-safe
via select_for_update().
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from django.conf import settings
from django.db import transaction

logger = logging.getLogger(__name__)


class RateLimitExceeded(Exception):
    def __init__(self, retry_after_seconds: int = 60):
        self.retry_after = retry_after_seconds
        super().__init__(f"Rate limit exceeded. Retry after {retry_after_seconds}s.")


def _models() -> list[str]:
    return [
        settings.GEMINI_PRIMARY_MODEL,
        settings.GEMINI_SECONDARY_MODEL,
    ]


def _rpm_limit() -> int:
    return getattr(settings, "GEMINI_RPM_LIMIT", 15)


def _rpd_limit() -> int:
    return getattr(settings, "GEMINI_RPD_LIMIT", 1500)


class RateLimiter:
    """
    Acquires a model slot before each API call.
    Rotates between primary and secondary model to double effective limits.
    """

    def acquire(self) -> str:
        """
        Returns a model ID that has capacity.
        Raises RateLimitExceeded if both models are saturated.
        """
        from apps.aiassistant.models import RateLimitState

        now = datetime.now(tz=timezone.utc)
        today = now.date()
        rpm = _rpm_limit()
        rpd = _rpd_limit()

        for model_id in _models():
            try:
                with transaction.atomic():
                    state, _ = RateLimitState.objects.select_for_update().get_or_create(
                        model_id=model_id,
                        defaults={
                            "minute_window_start": now,
                            "day_window_start": today,
                        },
                    )

                    # Reset minute window
                    if (now - state.minute_window_start).total_seconds() >= 60:
                        state.requests_this_minute = 0
                        state.minute_window_start = now

                    # Reset day window
                    if state.day_window_start < today:
                        state.requests_today = 0
                        state.day_window_start = today

                    if state.requests_this_minute >= rpm:
                        continue
                    if state.requests_today >= rpd:
                        continue

                    state.requests_this_minute += 1
                    state.requests_today += 1
                    state.save(update_fields=[
                        "requests_this_minute", "minute_window_start",
                        "requests_today", "day_window_start",
                    ])
                    logger.debug("Rate limiter granted %s (%d/min, %d/day)",
                                 model_id, state.requests_this_minute, state.requests_today)
                    return model_id
            except Exception:
                logger.exception("Rate limiter DB error for %s", model_id)
                continue

        retry = self._seconds_until_available()
        raise RateLimitExceeded(retry_after_seconds=retry)

    def _seconds_until_available(self) -> int:
        from apps.aiassistant.models import RateLimitState

        now = datetime.now(tz=timezone.utc)
        rpm = _rpm_limit()
        waits: list[int] = []

        for model_id in _models():
            try:
                state = RateLimitState.objects.get(model_id=model_id)
                if state.requests_this_minute >= rpm:
                    elapsed = (now - state.minute_window_start).total_seconds()
                    waits.append(max(1, int(60 - elapsed)))
            except RateLimitState.DoesNotExist:
                waits.append(1)

        return min(waits) if waits else 60

    def daily_usage(self) -> dict[str, int]:
        """Returns requests_today per model for display in settings."""
        from apps.aiassistant.models import RateLimitState

        result = {}
        for model_id in _models():
            try:
                state = RateLimitState.objects.get(model_id=model_id)
                today = datetime.now(tz=timezone.utc).date()
                result[model_id] = state.requests_today if state.day_window_start >= today else 0
            except RateLimitState.DoesNotExist:
                result[model_id] = 0
        return result
