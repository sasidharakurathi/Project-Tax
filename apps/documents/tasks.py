"""
Celery tasks for document processing.

Pipeline:
  bank_statement → CSV/XLSX parser → BankAccount + BankTransaction rows
  form16          → PDF text extraction (structured parsing Phase 2)
  form26as/ais    → PDF text extraction (structured parsing Phase 2)

Password-protected PDFs and Excel workbooks: if ``PdfPasswordRequired`` is
raised the task sets ``status=NEEDS_PASSWORD`` and records the message. The
user then supplies the password via the UI which re-queues this task with the
password in the document's ``_pdf_password`` field; the field is cleared
immediately after successful use.
"""
from __future__ import annotations

import logging

from celery import shared_task
from django.db import transaction

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=2, default_retry_delay=30)
def process_document(self, document_id: str) -> dict:
    """Parse an uploaded document and create downstream domain objects."""
    from apps.documents.models import Document, DocumentStatus

    try:
        doc = Document.objects.get(pk=document_id)
    except Document.DoesNotExist:
        logger.error("process_document: Document %s not found", document_id)
        return {"error": "not_found"}

    doc.status = DocumentStatus.PROCESSING
    doc.save(update_fields=["status", "updated_at"])

    # Grab and immediately clear any stored password (security: don't keep it).
    password = doc._pdf_password or ""
    if password:
        doc._pdf_password = ""
        doc.save(update_fields=["_pdf_password", "updated_at"])

    try:
        result = _dispatch(doc, password=password)
        with transaction.atomic():
            doc.status = DocumentStatus.DONE
            doc.parsed_data = result.get("summary", {})
            doc.row_count = result.get("row_count", 0)
            doc.save(update_fields=["status", "parsed_data", "row_count", "updated_at"])
        return result

    except _PdfPasswordRequired as exc:
        doc.status = DocumentStatus.NEEDS_PASSWORD
        doc.error_message = str(exc)
        doc.save(update_fields=["status", "error_message", "updated_at"])
        return {"error": "needs_password", "message": str(exc)}

    except Exception as exc:
        logger.exception("process_document: failed for %s", document_id)
        doc.status = DocumentStatus.FAILED
        doc.error_message = str(exc)
        doc.save(update_fields=["status", "error_message", "updated_at"])
        raise self.retry(exc=exc)


def _dispatch(doc, password: str = "") -> dict:  # noqa: ANN001
    from apps.documents.models import DocumentType

    if doc.doc_type == DocumentType.BANK_STATEMENT:
        return _process_bank_statement(doc, password=password)
    if doc.doc_type == DocumentType.FORM16:
        return _process_form16(doc, password=password)
    if doc.doc_type in (DocumentType.FORM26AS, DocumentType.AIS, DocumentType.TIS):
        return _process_26as_ais(doc, password=password)
    return {"summary": {}, "row_count": 0, "note": "No parser for this document type yet."}


def _process_bank_statement(doc, password: str = "") -> dict:  # noqa: ANN001
    from apps.documents.parsers.bank_csv import parse_bank_statement
    from apps.documents.parsers._pdf_utils import PdfPasswordRequired
    from apps.banking.services.importer import import_transactions

    try:
        result = parse_bank_statement(doc, password=password)
    except PdfPasswordRequired as exc:
        raise _PdfPasswordRequired(str(exc)) from exc
    if not result.success:
        raise ValueError("; ".join(result.errors) or "Parser returned no data")

    new_count = import_transactions(doc, result)
    # import_transactions() returns only newly-inserted rows (it dedupes so
    # re-processing the same statement is idempotent) — on a re-process this
    # is legitimately 0 even though all the transactions already exist, which
    # would otherwise show as a misleading "0 transactions" on the document.
    # Report the total the parser found instead; new_count is kept alongside
    # for transparency about what actually changed in this run.
    total_count = len(result.transactions)
    return {
        "summary": {
            "bank_name": result.bank_name,
            "account_last4": result.account_number_last4,
            "transactions": total_count,
            "new_transactions": new_count,
        },
        "row_count": total_count,
    }


def _process_form16(doc, password: str = "") -> dict:  # noqa: ANN001
    from apps.documents.parsers.form16 import parse_form16
    from apps.documents.parsers._pdf_utils import PdfPasswordRequired

    try:
        result = parse_form16(doc, password=password)
    except PdfPasswordRequired as exc:
        raise _PdfPasswordRequired(str(exc)) from exc
    return {"summary": result, "row_count": 1 if result else 0}


def _process_26as_ais(doc, password: str = "") -> dict:  # noqa: ANN001
    from apps.documents.parsers.form26as import parse_26as
    from apps.documents.parsers._pdf_utils import PdfPasswordRequired

    try:
        result = parse_26as(doc, password=password)
    except PdfPasswordRequired as exc:
        raise _PdfPasswordRequired(str(exc)) from exc
    return {"summary": result, "row_count": len(result.get("tds_entries", []))}


class _PdfPasswordRequired(Exception):
    """Internal sentinel so the task handler can set NEEDS_PASSWORD status."""
