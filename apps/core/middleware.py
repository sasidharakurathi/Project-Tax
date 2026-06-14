"""Middleware that captures request context for audit logging."""
from __future__ import annotations

import threading
from collections.abc import Callable

from django.http import HttpRequest, HttpResponse

_request_ctx = threading.local()


def get_current_ip() -> str | None:
    return getattr(_request_ctx, "ip_address", None)


def get_current_actor():  # noqa: ANN201 - returns User | None, avoid import cycle
    return getattr(_request_ctx, "actor", None)


class AuditContextMiddleware:
    """Stash the acting user and client IP in thread-local for audit records."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        _request_ctx.actor = getattr(request, "user", None)
        _request_ctx.ip_address = self._client_ip(request)
        try:
            return self.get_response(request)
        finally:
            _request_ctx.actor = None
            _request_ctx.ip_address = None

    @staticmethod
    def _client_ip(request: HttpRequest) -> str | None:
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
        if forwarded:
            return forwarded.split(",")[0].strip()
        return request.META.get("REMOTE_ADDR")
