"""
Manual expenses bounded context — Phase 2.

Expense — cash or non-bank expenses not captured by imported bank statements.
           Business expenses are flagged separately as they offset professional income.
"""
from __future__ import annotations

from decimal import Decimal

from django.db import models

from apps.core.models import TimeStampedModel


class ExpenseCategory(models.TextChoices):
    BUSINESS = "business", "Business / Professional"
    RENT = "rent", "Rent Paid"
    MEDICAL = "medical", "Medical"
    TRANSPORT = "transport", "Transport"
    FOOD = "food", "Food & Dining"
    UTILITIES = "utilities", "Utilities"
    EDUCATION = "education", "Education"
    OTHER = "other", "Other"


class Expense(TimeStampedModel):
    """One manual expense entry — typically cash or non-bank spending."""

    user = models.ForeignKey(
        "accounts.User", on_delete=models.CASCADE, related_name="manual_expenses"
    )
    financial_year = models.CharField(max_length=9, db_index=True)
    date = models.DateField()
    description = models.CharField(max_length=500)
    amount = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0"))
    category = models.CharField(
        max_length=20,
        choices=ExpenseCategory.choices,
        default=ExpenseCategory.OTHER,
    )
    is_business_expense = models.BooleanField(
        default=False,
        help_text="Deductible against freelance / professional income.",
    )
    notes = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ("-date",)

    def __str__(self) -> str:
        return f"{self.description[:40]} — Rs.{self.amount} ({self.date})"
