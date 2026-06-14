"""
Configurable tax-law storage.

The whole point: **tax law lives in the database, not in Python.** An admin (or
the Finance Act seed command) can update slabs, rates, rebates, surcharge bands,
cess and deduction limits for any financial year and regime *without a code
deploy*. The calculation services read these rows; they never hardcode numbers.
"""
from __future__ import annotations

from django.db import models

from apps.core.models import TimeStampedModel


class Regime(models.TextChoices):
    OLD = "old", "Old Regime"
    NEW = "new", "New Regime"


class TaxpayerCategory(models.TextChoices):
    """Age-based slab categories under the Income Tax Act."""

    GENERAL = "general", "General (< 60 yrs)"
    SENIOR = "senior", "Senior Citizen (60–79)"
    SUPER_SENIOR = "super_senior", "Super Senior (80+)"


class FinancialYear(TimeStampedModel):
    """A financial year, e.g. FY 2025-26 (Assessment Year 2026-27)."""

    label = models.CharField(max_length=9, unique=True, help_text="e.g. 2025-26")
    assessment_year = models.CharField(max_length=9, help_text="e.g. 2026-27")
    starts_on = models.DateField()
    ends_on = models.DateField()
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("-label",)

    def __str__(self) -> str:
        return f"FY {self.label}"


class TaxSlab(TimeStampedModel):
    """
    A single slab band for a (financial_year, regime, category).

    ``upper_bound`` NULL means "and above" (the top, open-ended slab).
    """

    financial_year = models.ForeignKey(
        FinancialYear, on_delete=models.CASCADE, related_name="slabs"
    )
    regime = models.CharField(max_length=4, choices=Regime.choices)
    category = models.CharField(
        max_length=12,
        choices=TaxpayerCategory.choices,
        default=TaxpayerCategory.GENERAL,
    )
    lower_bound = models.DecimalField(max_digits=14, decimal_places=2)
    upper_bound = models.DecimalField(
        max_digits=14, decimal_places=2, null=True, blank=True
    )
    rate_percent = models.DecimalField(max_digits=5, decimal_places=2)

    class Meta:
        ordering = ("financial_year", "regime", "category", "lower_bound")
        constraints = [
            models.UniqueConstraint(
                fields=["financial_year", "regime", "category", "lower_bound"],
                name="uniq_slab_band",
            )
        ]

    def __str__(self) -> str:
        upper = "∞" if self.upper_bound is None else f"{self.upper_bound:,.0f}"
        return (
            f"{self.financial_year.label} {self.regime} {self.category}: "
            f"{self.lower_bound:,.0f}–{upper} @ {self.rate_percent}%"
        )


class SurchargeBand(TimeStampedModel):
    """High-income surcharge band: applies above ``income_threshold``."""

    financial_year = models.ForeignKey(
        FinancialYear, on_delete=models.CASCADE, related_name="surcharge_bands"
    )
    regime = models.CharField(max_length=4, choices=Regime.choices)
    income_threshold = models.DecimalField(max_digits=16, decimal_places=2)
    rate_percent = models.DecimalField(max_digits=5, decimal_places=2)

    class Meta:
        ordering = ("financial_year", "regime", "income_threshold")

    def __str__(self) -> str:
        return (
            f"{self.financial_year.label} {self.regime}: "
            f">{self.income_threshold:,.0f} @ {self.rate_percent}%"
        )


class TaxParameter(TimeStampedModel):
    """
    Generic scalar tax parameter keyed by (financial_year, regime, key).

    Examples of ``key``:
      standard_deduction, cess_rate, rebate_87a_income_limit,
      rebate_87a_max_amount, sec44ada_rate, sec44ada_turnover_limit,
      surcharge_marginal_relief (bool-ish), rebate_includes_surcharge.

    ``law_section`` and ``source_reference`` feed the explainability layer so
    every number the engine emits can cite its origin.
    """

    financial_year = models.ForeignKey(
        FinancialYear, on_delete=models.CASCADE, related_name="parameters"
    )
    regime = models.CharField(
        max_length=4, choices=Regime.choices, blank=True,
        help_text="Blank = applies to both regimes.",
    )
    key = models.CharField(max_length=64)
    value = models.DecimalField(max_digits=16, decimal_places=4)
    law_section = models.CharField(max_length=64, blank=True)
    source_reference = models.CharField(max_length=255, blank=True)
    notes = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ("financial_year", "key", "regime")
        constraints = [
            models.UniqueConstraint(
                fields=["financial_year", "regime", "key"],
                name="uniq_tax_parameter",
            )
        ]

    def __str__(self) -> str:
        scope = self.regime or "both"
        return f"{self.financial_year.label}/{scope}/{self.key}={self.value}"


class DeductionLimit(TimeStampedModel):
    """
    Maximum deduction under a Chapter VI-A section for a financial year.

    ``allowed_in_new_regime`` flags the handful (e.g. 80CCD(2) employer NPS)
    that survive in the new regime.
    """

    financial_year = models.ForeignKey(
        FinancialYear, on_delete=models.CASCADE, related_name="deduction_limits"
    )
    section = models.CharField(max_length=20, help_text="e.g. 80C, 80D, 80CCD1B")
    label = models.CharField(max_length=120)
    max_amount = models.DecimalField(
        max_digits=14, decimal_places=2, null=True, blank=True,
        help_text="NULL = no fixed cap (e.g. 80CCD(2) is salary-percentage based).",
    )
    allowed_in_new_regime = models.BooleanField(default=False)
    law_section = models.CharField(max_length=64, blank=True)
    source_reference = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ("financial_year", "section")
        constraints = [
            models.UniqueConstraint(
                fields=["financial_year", "section"], name="uniq_deduction_limit"
            )
        ]

    def __str__(self) -> str:
        return f"{self.financial_year.label} {self.section} ≤ {self.max_amount}"


class TaxCalculation(TimeStampedModel):
    """
    Persisted snapshot of a computed liability for a user + FY + regime.

    The full explainable breakdown is stored in ``result`` (JSON) so the UI and
    reports can render the exact steps that produced the number later.
    """

    user = models.ForeignKey(
        "accounts.User", on_delete=models.CASCADE, related_name="tax_calculations"
    )
    financial_year = models.ForeignKey(FinancialYear, on_delete=models.PROTECT)
    regime = models.CharField(max_length=4, choices=Regime.choices)
    taxable_income = models.DecimalField(max_digits=16, decimal_places=2)
    total_tax = models.DecimalField(max_digits=16, decimal_places=2)
    result = models.JSONField(default=dict)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self) -> str:
        return (
            f"{self.user.email} {self.financial_year.label} "
            f"{self.regime}: ₹{self.total_tax:,.0f}"
        )
