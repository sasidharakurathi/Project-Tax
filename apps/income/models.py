"""
Income bounded context — Phase 2.

SalaryRecord    — annual/partial salary from one employer per FY
FreelanceIncome — per-invoice freelance / consulting / professional income
"""
from __future__ import annotations

from decimal import Decimal

from django.db import models

from apps.core.models import TimeStampedModel


class SalaryRecord(TimeStampedModel):
    """
    One employer's salary data for a financial year.

    Stores annual totals (or totals for the period worked at that employer).
    Multiple records per user per FY are allowed if the user changed jobs.
    unique_together prevents duplicate entries for the same employer in the
    same FY.
    """

    user = models.ForeignKey(
        "accounts.User", on_delete=models.CASCADE, related_name="salary_records"
    )
    financial_year = models.CharField(max_length=9, db_index=True)
    employer_name = models.CharField(max_length=200)
    employer_pan = models.CharField(max_length=10, blank=True)
    gross_salary = models.DecimalField(max_digits=14, decimal_places=2)
    hra_received = models.DecimalField(
        "HRA received",
        max_digits=14,
        decimal_places=2,
        default=Decimal("0"),
        help_text="HRA component received (for Sec 10(13A) exemption working).",
    )
    other_allowances = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0"),
        help_text="Other taxable allowances included in gross salary.",
    )
    professional_tax = models.DecimalField(
        "professional tax deducted",
        max_digits=14,
        decimal_places=2,
        default=Decimal("0"),
        help_text="Professional tax deducted by employer (Sec 16(iii)).",
    )
    tds_deducted = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0"),
        help_text="Total TDS (income tax) deducted at source by employer.",
    )
    notes = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ("-financial_year", "employer_name")
        unique_together = [("user", "financial_year", "employer_name")]
        verbose_name = "Salary record"

    def __str__(self) -> str:
        return f"{self.employer_name} — FY {self.financial_year}"


class FreelanceIncome(TimeStampedModel):
    """One invoice / payment received from a freelance or consulting client."""

    user = models.ForeignKey(
        "accounts.User", on_delete=models.CASCADE, related_name="freelance_income_records"
    )
    financial_year = models.CharField(max_length=9, db_index=True)
    client_name = models.CharField(max_length=200)
    client_pan = models.CharField(max_length=10, blank=True)
    invoice_date = models.DateField()
    description = models.CharField(max_length=500)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    tds_deducted = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0"),
        help_text="TDS deducted by client (usually 10% under Sec 194J).",
    )
    invoice_number = models.CharField(max_length=50, blank=True)

    class Meta:
        ordering = ("-invoice_date",)
        verbose_name = "Freelance income"
        verbose_name_plural = "Freelance income"

    def __str__(self) -> str:
        return f"{self.client_name} — Rs.{self.amount} ({self.invoice_date})"
