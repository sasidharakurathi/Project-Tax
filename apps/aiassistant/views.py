from __future__ import annotations

import json

from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import render, redirect
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.aiassistant.forms import APICredentialForm
from apps.aiassistant.rate_limiter import RateLimiter
from apps.aiassistant.services import ChatService


@login_required
@require_POST
def chat(request: HttpRequest) -> HttpResponse:
    try:
        body = json.loads(request.body)
    except Exception:
        return JsonResponse({"error": "Invalid JSON"}, status=400)

    message = (body.get("message") or "").strip()
    if not message:
        return JsonResponse({"error": "Empty message"}, status=400)

    conversation_id_raw = body.get("conversation_id")
    try:
        conversation_id = int(conversation_id_raw) if conversation_id_raw else None
    except (ValueError, TypeError):
        conversation_id = None  # stale / non-integer id → start a new conversation

    current_url = body.get("current_url", "/")
    financial_year = body.get("financial_year", "")

    svc = ChatService()
    response = svc.send(
        user=request.user,
        message=message,
        conversation_id=conversation_id,
        current_url=current_url,
        financial_year=financial_year or None,
    )

    return JsonResponse({
        "reply": response.message,
        "conversation_id": response.conversation_id,
        "model_used": response.model_used,
        "is_degraded": response.is_degraded,
        "tools_used": response.tool_calls_made or [],
    })


@login_required
def settings_page(request: HttpRequest) -> HttpResponse:
    from apps.aiassistant.models import APICredential

    try:
        cred = APICredential.objects.get(user=request.user)
    except APICredential.DoesNotExist:
        cred = None

    if request.method == "POST":
        form = APICredentialForm(request.POST, instance=cred)
        if form.is_valid():
            saved = form.save_with_user(request.user)

            # Validate the key immediately
            from apps.aiassistant.providers.router import get_provider
            provider = get_provider(request.user)
            if provider:
                ok = provider.validate_key()
                saved.validated_ok = ok
                saved.last_validated_at = timezone.now()
                saved.save(update_fields=["validated_ok", "last_validated_at"])

            return redirect("/ai/settings/")
    else:
        initial = {}
        if cred:
            initial = {"provider": cred.provider, "model_override": cred.model_override}
        form = APICredentialForm(instance=cred, initial=initial)

    rate_limiter = RateLimiter()
    daily_usage = rate_limiter.daily_usage()

    return render(request, "aiassistant/settings.html", {
        "form": form,
        "credential": cred,
        "daily_usage": daily_usage,
    })


@login_required
def new_conversation(request: HttpRequest) -> HttpResponse:
    """Start a fresh conversation (clears widget state)."""
    return JsonResponse({"conversation_id": None})
