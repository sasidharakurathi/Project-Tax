"""
Tests for apps.documents.tasks dispatch/password wiring.

Covers the bank-statement path specifically: parse_bank_statement() raising
PdfPasswordRequired (e.g. an encrypted .xlsx) must be converted to the
task-internal _PdfPasswordRequired sentinel, the same way the Form16/26AS
paths already do, so process_document() sets NEEDS_PASSWORD instead of
letting the exception bubble up as a hard failure.
"""
from __future__ import annotations

import pytest

from apps.documents.models import Document, DocumentType
from apps.documents.parsers._pdf_utils import PdfPasswordRequired
from apps.documents.tasks import _PdfPasswordRequired, _process_bank_statement

pytestmark = pytest.mark.django_db


@pytest.fixture
def user(django_user_model):
    return django_user_model.objects.create_user(
        username="task-tester", email="task-tester@example.com", password="pass12345"
    )


@pytest.fixture
def doc(user):
    return Document.objects.create(
        user=user,
        original_filename="statement.xlsx",
        doc_type=DocumentType.BANK_STATEMENT,
        financial_year="2025-26",
    )


def test_process_bank_statement_converts_password_required(doc, monkeypatch):
    def fake_parse(doc, password=""):
        raise PdfPasswordRequired("This Excel file is password-protected.")

    monkeypatch.setattr(
        "apps.documents.parsers.bank_csv.parse_bank_statement", fake_parse
    )

    with pytest.raises(_PdfPasswordRequired):
        _process_bank_statement(doc, password="")


def test_process_bank_statement_passes_password_through(doc, monkeypatch):
    received = {}

    def fake_parse(doc, password=""):
        received["password"] = password
        from apps.documents.parsers.base import ParseResult

        result = ParseResult()
        result.success = False
        result.errors = ["no data"]
        return result

    monkeypatch.setattr(
        "apps.documents.parsers.bank_csv.parse_bank_statement", fake_parse
    )

    with pytest.raises(ValueError):
        _process_bank_statement(doc, password="the-password")

    assert received["password"] == "the-password"


def test_reprocessing_already_imported_statement_reports_total_not_zero(doc, monkeypatch):
    """Regression test: re-running a document whose transactions were already
    imported (e.g. the user re-enters the password, or the task retries)
    must not report "0 transactions" just because import_transactions()
    correctly returns 0 *new* rows for an idempotent re-import."""
    from datetime import date
    from decimal import Decimal

    from apps.documents.parsers.base import ParsedTransaction, ParseResult

    def fake_parse(doc, password=""):
        return ParseResult(
            success=True,
            bank_name="SBI",
            account_number_last4="6676",
            transactions=[
                ParsedTransaction(
                    transaction_date=date(2025, 4, 1),
                    description="SALARY CREDIT",
                    credit=Decimal("1000.00"),
                ),
            ],
        )

    monkeypatch.setattr(
        "apps.documents.parsers.bank_csv.parse_bank_statement", fake_parse
    )
    # import_transactions() finding everything already imported (0 new).
    monkeypatch.setattr(
        "apps.banking.services.importer.import_transactions", lambda doc, result: 0
    )

    result = _process_bank_statement(doc, password="")

    assert result["row_count"] == 1
    assert result["summary"]["transactions"] == 1
    assert result["summary"]["new_transactions"] == 0
