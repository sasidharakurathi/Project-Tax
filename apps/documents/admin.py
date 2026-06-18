from django.contrib import admin

from apps.documents.models import Document


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = (
        "original_filename", "doc_type", "financial_year",
        "status", "row_count", "file_size_kb", "user", "created_at",
    )
    list_filter = ("doc_type", "status", "financial_year")
    search_fields = ("original_filename", "user__email")
    readonly_fields = (
        "id", "created_at", "updated_at", "status",
        "parsed_data", "error_message", "row_count",
    )
