"""
Banking bounded context.

BankAccount       — one per bank account per user (created from statement import)
BankTransaction   — individual debit/credit rows imported from statements
TransactionCategory — income / expense / transfer / investment / tax buckets
CategorizationRule  — regex patterns that auto-label transactions on import
"""
from __future__ import annotations

from decimal import Decimal

from django.db import models

from apps.core.models import TimeStampedModel


class AccountType(models.TextChoices):
    SAVINGS = "savings", "Savings Account"
    CURRENT = "current", "Current Account"
    OD = "od", "Overdraft / CC Account"


class CategoryType(models.TextChoices):
    INCOME = "income", "Income"
    EXPENSE = "expense", "Expense"
    INVESTMENT = "investment", "Investment"
    TAX = "tax", "Tax Payment"
    TRANSFER = "transfer", "Transfer / Internal"


class TransactionCategory(TimeStampedModel):
    """A bucket for grouping transactions by economic purpose."""

    name = models.CharField(max_length=80)
    slug = models.SlugField(unique=True)
    category_type = models.CharField(max_length=12, choices=CategoryType.choices)
    is_system = models.BooleanField(
        default=False,
        help_text="System categories cannot be deleted by users.",
    )

    class Meta:
        ordering = ("category_type", "name")
        verbose_name = "Transaction category"
        verbose_name_plural = "Transaction categories"

    def __str__(self) -> str:
        return f"{self.name} ({self.get_category_type_display()})"


class CategorizationRule(TimeStampedModel):
    """
    Case-insensitive regex applied to transaction descriptions on import.

    Higher ``priority`` wins when multiple rules match the same description.
    ``match_count`` increments each time this rule fires, giving a feedback loop
    for sorting rules by usefulness.
    """

    pattern = models.CharField(
        max_length=300,
        help_text="Python regex, case-insensitive, matched against description.",
    )
    category = models.ForeignKey(
        TransactionCategory, on_delete=models.CASCADE, related_name="rules"
    )
    priority = models.PositiveSmallIntegerField(default=50)
    notes = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)
    match_count = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ("-priority", "pattern")

    def __str__(self) -> str:
        return f"/{self.pattern}/ -> {self.category.name} (pri={self.priority})"


class BankAccount(TimeStampedModel):
    """Represents one bank account, created when a statement is imported."""

    user = models.ForeignKey(
        "accounts.User", on_delete=models.CASCADE, related_name="bank_accounts"
    )
    bank_name = models.CharField(max_length=100)
    account_number_last4 = models.CharField(max_length=4, blank=True)
    account_type = models.CharField(
        max_length=8,
        choices=AccountType.choices,
        default=AccountType.SAVINGS,
    )
    source_document = models.ForeignKey(
        "documents.Document",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    class Meta:
        ordering = ("bank_name",)

    def __str__(self) -> str:
        tail = f" ...{self.account_number_last4}" if self.account_number_last4 else ""
        return f"{self.bank_name}{tail}"


class BankTransaction(TimeStampedModel):
    """A single row from a bank statement."""

    account = models.ForeignKey(
        BankAccount, on_delete=models.CASCADE, related_name="transactions"
    )
    transaction_date = models.DateField(db_index=True)
    value_date = models.DateField(null=True, blank=True)
    description = models.TextField()
    debit = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0"))
    credit = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0"))
    balance = models.DecimalField(
        max_digits=14, decimal_places=2, null=True, blank=True
    )
    utr_ref = models.CharField(max_length=50, blank=True, db_index=True)
    merchant = models.CharField(max_length=255, blank=True)
    category = models.ForeignKey(
        TransactionCategory,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="transactions",
    )
    is_categorized_manually = models.BooleanField(default=False)
    financial_year = models.CharField(max_length=9, blank=True, db_index=True)
    source_document = models.ForeignKey(
        "documents.Document",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="transactions",
    )
    raw_row = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ("-transaction_date",)
        indexes = [
            models.Index(fields=["account", "-transaction_date"]),
            models.Index(fields=["financial_year", "category"]),
        ]

    def __str__(self) -> str:
        amount = f"+{self.credit}" if self.credit else f"-{self.debit}"
        return f"{self.transaction_date} | {self.description[:40]} | {amount}"

    @property
    def amount(self) -> Decimal:
        """Signed amount: credit positive, debit negative."""
        return self.credit - self.debit

    @property
    def is_credit(self) -> bool:
        return self.credit > Decimal("0")
