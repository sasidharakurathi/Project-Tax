"""
Tests for the document upload/unlock views.

In dev, CELERY_TASK_ALWAYS_EAGER=True runs process_document synchronously
inside the view, which can change the document's status before the view
renders its response. These tests pin that the view always reloads the row
from the DB before rendering, so the UI never shows stale state.
"""
from __future__ import annotations

import io

import pytest
from django.urls import reverse
from pypdf import PdfWriter

from apps.documents.models import Document, DocumentStatus, DocumentType

pytestmark = pytest.mark.django_db


@pytest.fixture
def user(django_user_model):
    return django_user_model.objects.create_user(
        username="view-tester", email="view-tester@example.com", password="pass12345"
    )


def _encrypted_pdf_bytes(password: str) -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    writer.encrypt(password)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def test_upload_of_encrypted_pdf_ends_in_needs_password(client, user):
    client.force_login(user)
    pdf_bytes = _encrypted_pdf_bytes("secret123")
    from django.core.files.uploadedfile import SimpleUploadedFile

    response = client.post(
        reverse("documents:upload"),
        {
            "file": SimpleUploadedFile("form16.pdf", pdf_bytes),
            "doc_type": DocumentType.FORM16,
            "financial_year": "2025-26",
        },
        HTTP_HX_REQUEST="true",
    )

    assert response.status_code == 200
    doc = Document.objects.get(user=user)
    assert doc.status == DocumentStatus.NEEDS_PASSWORD
    # The rendered row must reflect the real (refreshed) status, not the
    # PENDING value the view held in memory before the eager task ran.
    assert b"Password required" in response.content


def test_unlock_with_correct_password_processes_document(client, user):
    client.force_login(user)
    doc = Document.objects.create(
        user=user,
        original_filename="form16.pdf",
        doc_type=DocumentType.FORM16,
        financial_year="2025-26",
        status=DocumentStatus.NEEDS_PASSWORD,
    )
    from django.core.files.base import ContentFile

    doc.file.save("form16.pdf", ContentFile(_encrypted_pdf_bytes("secret123")))

    response = client.post(
        reverse("documents:unlock", args=[doc.pk]),
        {"pdf_password": "secret123"},
        HTTP_HX_REQUEST="true",
    )

    assert response.status_code == 200
    doc.refresh_from_db()
    assert doc.status == DocumentStatus.DONE
    assert doc._pdf_password == ""  # cleared after use
    assert b"View document" in response.content


def test_unlock_with_wrong_password_stays_needs_password_with_message(client, user):
    client.force_login(user)
    doc = Document.objects.create(
        user=user,
        original_filename="form16.pdf",
        doc_type=DocumentType.FORM16,
        financial_year="2025-26",
        status=DocumentStatus.NEEDS_PASSWORD,
    )
    from django.core.files.base import ContentFile

    doc.file.save("form16.pdf", ContentFile(_encrypted_pdf_bytes("secret123")))

    response = client.post(
        reverse("documents:unlock", args=[doc.pk]),
        {"pdf_password": "wrong-password"},
        HTTP_HX_REQUEST="true",
    )

    assert response.status_code == 200
    doc.refresh_from_db()
    assert doc.status == DocumentStatus.NEEDS_PASSWORD
    assert b"Incorrect password" in response.content
