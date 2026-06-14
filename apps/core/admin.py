from django.contrib import admin

from apps.core.models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("timestamp", "actor", "action", "summary", "ip_address")
    list_filter = ("action", "timestamp")
    search_fields = ("summary", "target_type", "target_id")
    readonly_fields = (
        "id", "timestamp", "actor", "action", "target_type",
        "target_id", "summary", "metadata", "ip_address",
    )

    def has_add_permission(self, request) -> bool:  # noqa: ARG002
        return False  # audit log is append-only, written programmatically

    def has_change_permission(self, request, obj=None) -> bool:  # noqa: ARG002
        return False
