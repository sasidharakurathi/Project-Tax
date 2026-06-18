"""Tests for the regex-based transaction categorizer."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from apps.banking.models import (
    BankAccount,
    BankTransaction,
    CategorizationRule,
    TransactionCategory,
)
from apps.banking.services.categorizer import CategorizationService

pytestmark = pytest.mark.django_db


@pytest.fixture
def user(django_user_model):
    return django_user_model.objects.create_user(
        username="cat-tester", email="cat-tester@example.com", password="pass12345"
    )


@pytest.fixture
def account(user):
    return BankAccount.objects.create(user=user, bank_name="Test Bank")


def _txn(account, description, **kw) -> BankTransaction:
    defaults = dict(
        transaction_date=date(2025, 4, 1),
        description=description,
        financial_year="2025-26",
    )
    defaults.update(kw)
    return BankTransaction.objects.create(account=account, **defaults)


def test_first_matching_rule_by_priority_wins(account):
    salary = TransactionCategory.objects.create(
        name="Salary", slug="salary", category_type="income"
    )
    generic_income = TransactionCategory.objects.create(
        name="Other Income", slug="other-income", category_type="income"
    )
    CategorizationRule.objects.create(
        pattern="salary", category=generic_income, priority=10
    )
    CategorizationRule.objects.create(
        pattern="salary", category=salary, priority=90
    )

    txn = _txn(account, "SALARY CREDIT ACME CORP", credit=Decimal("85000"))
    categorized = CategorizationService().categorize_bulk([txn])

    txn.refresh_from_db()
    assert categorized == 1
    assert txn.category == salary


def test_manually_categorized_transactions_are_skipped(account):
    category = TransactionCategory.objects.create(
        name="Food", slug="food", category_type="expense"
    )
    CategorizationRule.objects.create(pattern="swiggy", category=category, priority=50)

    txn = _txn(
        account,
        "SWIGGY ORDER",
        debit=Decimal("450"),
        is_categorized_manually=True,
    )
    categorized = CategorizationService().categorize_bulk([txn])

    txn.refresh_from_db()
    assert categorized == 0
    assert txn.category is None


def test_unmatched_transaction_stays_uncategorized(account):
    category = TransactionCategory.objects.create(
        name="Food", slug="food", category_type="expense"
    )
    CategorizationRule.objects.create(pattern="swiggy", category=category, priority=50)

    txn = _txn(account, "RANDOM MERCHANT XYZ", debit=Decimal("100"))
    categorized = CategorizationService().categorize_bulk([txn])

    txn.refresh_from_db()
    assert categorized == 0
    assert txn.category is None


def test_match_count_increments_on_rule(account):
    category = TransactionCategory.objects.create(
        name="Food", slug="food", category_type="expense"
    )
    rule = CategorizationRule.objects.create(
        pattern="swiggy", category=category, priority=50
    )

    txn1 = _txn(account, "SWIGGY ORDER 1", debit=Decimal("100"))
    txn2 = _txn(account, "SWIGGY ORDER 2", debit=Decimal("200"))
    CategorizationService().categorize_bulk([txn1, txn2])

    rule.refresh_from_db()
    assert rule.match_count == 2


def test_inactive_rule_is_not_applied(account):
    category = TransactionCategory.objects.create(
        name="Food", slug="food", category_type="expense"
    )
    CategorizationRule.objects.create(
        pattern="swiggy", category=category, priority=50, is_active=False
    )

    txn = _txn(account, "SWIGGY ORDER", debit=Decimal("100"))
    categorized = CategorizationService().categorize_bulk([txn])

    txn.refresh_from_db()
    assert categorized == 0
    assert txn.category is None


@pytest.fixture
def seeded():
    """Loads the real seed_categories ruleset, since the direction-aware UPI/NEFT
    rules below are regression-tested against the actual production rules, not
    hand-rolled ones (those rules previously swallowed real income credits into
    "transfer" categories — see seed_categories.py RULES comments)."""
    from django.core.management import call_command

    call_command("seed_categories")


def test_upi_credit_is_other_income_not_transfer(account, seeded):
    txn = _txn(
        account,
        "DEP TFR UPI/CR/123456 SOMEONE ELSE",
        credit=Decimal("300"),
    )
    CategorizationService().categorize_bulk([txn])

    txn.refresh_from_db()
    assert txn.category is not None
    assert txn.category.slug == "other-income"


def test_upi_debit_stays_transfer(account, seeded):
    txn = _txn(
        account,
        "WDL TFR UPI/DR/123456 SOMEONE",
        debit=Decimal("20"),
    )
    CategorizationService().categorize_bulk([txn])

    txn.refresh_from_db()
    assert txn.category is not None
    assert txn.category.slug == "upi-transfer"


def test_neft_credit_is_other_income_not_transfer(account, seeded):
    txn = _txn(
        account,
        "DEP TFR   NEFT*CITI0100000*CITIN26682017872*PAYPAL PAYMENTS",
        credit=Decimal("49373.17"),
    )
    CategorizationService().categorize_bulk([txn])

    txn.refresh_from_db()
    assert txn.category is not None
    assert txn.category.slug == "other-income"


def test_neft_debit_stays_bank_transfer(account, seeded):
    txn = _txn(
        account,
        "WDL TFR NEFT OUTWARD TO SOMEONE ELSE",
        debit=Decimal("5000"),
    )
    CategorizationService().categorize_bulk([txn])

    txn.refresh_from_db()
    assert txn.category is not None
    assert txn.category.slug == "bank-transfer"
