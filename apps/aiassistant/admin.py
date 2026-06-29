from django.contrib import admin

from apps.aiassistant.models import APICredential, Conversation, Message, RateLimitState


@admin.register(APICredential)
class APICredentialAdmin(admin.ModelAdmin):
    list_display = ("user", "provider", "has_key", "validated_ok", "last_validated_at")
    readonly_fields = ("last_validated_at", "validated_ok")
    exclude = ("_api_key",)


@admin.register(RateLimitState)
class RateLimitStateAdmin(admin.ModelAdmin):
    list_display = ("model_id", "requests_this_minute", "requests_today", "day_window_start")


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ("user", "title", "financial_year", "created_at")


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("conversation", "role", "model_used", "is_error", "created_at")
    list_filter = ("role", "is_error")
