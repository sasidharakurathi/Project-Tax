"""
Document storage for TaxPilot AI.

Users upload PDFs, CSVs, and spreadsheets (bank statements, Form 16, 26AS,
AIS). This model tracks metadata, status, and the structured parsed payload so
every downstream service (tax engine, banking, income) can consume clean data.
"""
from __future__ import annotations

import os

from django.db import models

from apps.core.models import TimeStampedModel


def _upload_path(instance: "Document", filename: str) -> str:
    safe = os.path.basename(filename)
    return f"documents/{instance.user_id}/{safe}"


class DocumentType(models.TextChoices):
    BANK_STATEMENT = "bank_statement", "Bank Statement"
    FORM16 = "form16", "Form 16"
    FORM26AS = "form26as", "Form 26AS"
    AIS = "ais", "AIS (Annual Information Statement)"
    TIS = "tis", "TIS (Taxpayer Information Summary)"
    OTHER = "other", "Other"


class DocumentStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    PROCESSING = "processing", "Processing"
    DONE = "done", "Processed"
    FAILED = "failed", "Failed"
    NEEDS_PASSWORD = "needs_password", "Password Required"


class Document(TimeStampedModel):
    """A user-uploaded financial document and its parsed payload."""

    user = models.ForeignKey(
        "accounts.User", on_delete=models.CASCADE, related_name="documents"
    )
    file = models.FileField(upload_to=_upload_path)
    original_filename = models.CharField(max_length=255)
    doc_type = models.CharField(
        max_length=20,
        choices=DocumentType.choices,
        default=DocumentType.OTHER,
    )
    financial_year = models.CharField(
        max_length=9, blank=True, help_text="e.g. 2025-26"
    )
    status = models.CharField(
        max_length=16,
        choices=DocumentStatus.choices,
        default=DocumentStatus.PENDING,
    )
    parsed_data = models.JSONField(default=dict, blank=True)
    error_message = models.TextField(blank=True)
    file_size = models.PositiveIntegerField(default=0, help_text="Bytes")
    mime_type = models.CharField(max_length=100, blank=True)
    row_count = models.PositiveIntegerField(
        default=0, help_text="Rows/transactions extracted"
    )
    # Temporary password for encrypted PDFs.
    # Stored only while waiting for the task to re-run; cleared immediately after
    # successful decryption. Never logged or exposed in templates.
    _pdf_password = models.CharField(
        max_length=200,
        blank=True,
        db_column="pdf_password",
        help_text="Cleared after use. Only set when PDF is password-protected.",
    )

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "Document"

    def __str__(self) -> str:
        return f"{self.original_filename} ({self.get_doc_type_display()}) — {self.get_status_display()}"

    @property
    def file_ext(self) -> str:
        _, ext = os.path.splitext(self.original_filename)
        return ext.lower()

    @property
    def is_pdf(self) -> bool:
        return self.file_ext == ".pdf"

    @property
    def is_spreadsheet(self) -> bool:
        return self.file_ext in {".csv", ".xlsx", ".xls"}

    @property
    def file_size_kb(self) -> str:
        if self.file_size < 1024:
            return f"{self.file_size} B"
        if self.file_size < 1024 * 1024:
            return f"{self.file_size / 1024:.1f} KB"
        return f"{self.file_size / 1024 / 1024:.1f} MB"
