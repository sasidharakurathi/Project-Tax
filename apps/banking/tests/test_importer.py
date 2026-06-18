"""
Tests for the bank-transaction importer.

Pins the idempotent-reimport guarantee and FY-label derivation that the
dashboard, transaction list, and categorizer all depend on.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from apps.banking.models import BankAccount, BankTransaction
from apps.banking.services.importer import financial_year_for, import_transactions
from apps.documents.models import Document, DocumentType
from apps.documents.parsers.base import ParsedTransaction, ParseResult

pytestmark = pytest.mark.django_db


@pytest.fixture
def user(django_user_model):
    return django_user_model.objects.create_user(
        username="importer-tester",
        email="importer-tester@example.com",
        password="pass12345",
    )


@pytest.fixture
def doc(user):
    return Document.objects.create(
        user=user,
        original_filename="statement.csv",
        doc_type=DocumentType.BANK_STATEMENT,
        financial_year="2025-26",
    )


def _result(*txns: ParsedTransaction, bank_name="HDFC Bank", last4="1234") -> ParseResult:
    return ParseResult(
        success=True,
        bank_name=bank_name,
        account_number_last4=last4,
        transactions=list(txns),
    )


def test_financial_year_for_april_is_new_fy():
    assert financial_year_for(date(2025, 4, 1)) == "2025-26"


def test_financial_year_for_march_is_prior_fy():
    assert financial_year_for(date(2025, 3, 31)) == "2024-25"


def test_import_creates_account_and_transactions(doc):
    result = _result(
        ParsedTransaction(
            transaction_date=date(2025, 4, 1),
            description="SALARY CREDIT ACME CORP",
            credit=Decimal("85000.00"),
        ),
        ParsedTransaction(
            transaction_date=date(2025, 4, 3),
            description="SWIGGY ORDER",
            debit=Decimal("450.00"),
        ),
    )

    count = import_transactions(doc, result)

    assert count == 2
    account = BankAccount.objects.get(user=doc.user)
    assert account.bank_name == "HDFC Bank"
    assert account.account_number_last4 == "1234"
    assert BankTransaction.objects.filter(account=account).count() == 2

    txn = BankTransaction.objects.get(description="SALARY CREDIT ACME CORP")
    assert txn.financial_year == "2025-26"
    assert txn.amount == Decimal("85000.00")
    assert txn.is_credit is True


def test_reimport_same_statement_is_idempotent(doc):
    result = _result(
        ParsedTransaction(
            transaction_date=date(2025, 4, 1),
            description="SALARY CREDIT ACME CORP",
            credit=Decimal("85000.00"),
        ),
    )

    first_count = import_transactions(doc, result)
    second_count = import_transactions(doc, result)

    assert first_count == 1
    assert second_count == 0
    assert BankTransaction.objects.count() == 1


def test_reuses_existing_account_for_same_user_and_bank(doc):
    result = _result(
        ParsedTransaction(
            transaction_date=date(2025, 4, 1),
            description="FIRST TXN",
            credit=Decimal("100.00"),
        ),
    )
    import_transactions(doc, result)

    other_doc = Document.objects.create(
        user=doc.user,
        original_filename="statement2.csv",
        doc_type=DocumentType.BANK_STATEMENT,
        financial_year="2025-26",
    )
    second_result = _result(
        ParsedTransaction(
            transaction_date=date(2025, 5, 1),
            description="SECOND TXN",
            credit=Decimal("200.00"),
        ),
    )
    import_transactions(other_doc, second_result)

    assert BankAccount.objects.filter(user=doc.user, bank_name="HDFC Bank").count() == 1
