"""
Tests for DocumentUploadForm's cross-field validation.

A mismatched doc_type/extension (e.g. a PDF uploaded as "Bank Statement")
used to slip past validation and fail deep inside the Celery task after two
retries with a confusing error. The form should reject it immediately.
"""
from __future__ import annotations

from django.core.files.uploadedfile import SimpleUploadedFile

from apps.documents.forms import DocumentUploadForm
from apps.documents.models import DocumentType


def _file(name: str, content: bytes = b"data") -> SimpleUploadedFile:
    return SimpleUploadedFile(name, content)


def test_pdf_for_bank_statement_is_rejected():
    form = DocumentUploadForm(
        data={"doc_type": DocumentType.BANK_STATEMENT, "financial_year": "2025-26"},
        files={"file": _file("statement.pdf", b"%PDF-1.4")},
    )
    assert not form.is_valid()
    assert "bank statement" in str(form.errors).lower()


def test_csv_for_form16_is_rejected():
    form = DocumentUploadForm(
        data={"doc_type": DocumentType.FORM16, "financial_year": "2025-26"},
        files={"file": _file("form16.csv", b"a,b,c")},
    )
    assert not form.is_valid()
    assert "form 16" in str(form.errors).lower()


def test_csv_for_bank_statement_is_accepted():
    form = DocumentUploadForm(
        data={"doc_type": DocumentType.BANK_STATEMENT, "financial_year": "2025-26"},
        files={"file": _file("statement.csv", b"Date,Description,Debit,Credit\n")},
    )
    assert form.is_valid(), form.errors


def test_pdf_for_form16_is_accepted():
    form = DocumentUploadForm(
        data={"doc_type": DocumentType.FORM16, "financial_year": "2025-26"},
        files={"file": _file("form16.pdf", b"%PDF-1.4")},
    )
    assert form.is_valid(), form.errors
