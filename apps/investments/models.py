"""
Investments & Deductions bounded context — Phase 2.

Investment — one deduction entry (80C instrument, 80D premium, NPS, etc.)
             keyed by section so the tax engine can consume it directly.
"""
from __future__ import annotations

from decimal import Decimal

from django.db import models

from apps.core.models import TimeStampedModel


class InvestmentSection(models.TextChoices):
    # Section values match TaxComputationInput.deductions keys exactly.
    SEC_80C = "80C", "80C — ELSS / PPF / LIC / NSC / tuition fees / home loan principal"
    SEC_80CCD1B = "80CCD1B", "80CCD(1B) — Additional NPS (up to Rs.50,000 extra)"
    SEC_80D = "80D", "80D — Health insurance premium"
    SEC_24B = "24B", "24(b) — Home loan interest (up to Rs.2,00,000)"
    SEC_80E = "80E", "80E — Education loan interest (no cap, 8 years)"
    SEC_80TTA = "80TTA", "80TTA — Savings account interest (up to Rs.10,000)"
    SEC_80G = "80G", "80G — Donations to approved funds / trusts"


class InvestmentInstrument(models.TextChoices):
    # 80C instruments
    ELSS = "elss", "ELSS Mutual Fund"
    PPF = "ppf", "PPF"
    EPF = "epf", "EPF (employee contribution)"
    LIC = "lic", "LIC Premium"
    NSC = "nsc", "NSC"
    FD_5YR = "fd_5yr", "5-year Tax Saver FD"
    SUKANYA = "sukanya", "Sukanya Samriddhi Yojana"
    NPS_80C = "nps_80c", "NPS (employee — within 80C)"
    TUITION_FEES = "tuition_fees", "Tuition Fees (children)"
    HOME_LOAN_PRINCIPAL = "home_loan_principal", "Home Loan Principal"
    # 80CCD(1B)
    NPS_ADDITIONAL = "nps_additional", "NPS (additional 80CCD1B)"
    # 80D
    HEALTH_INSURANCE = "health_insurance", "Health Insurance Premium"
    PREVENTIVE_CHECKUP = "preventive_checkup", "Preventive Health Checkup"
    # 24B
    HOME_LOAN_INTEREST = "home_loan_interest", "Home Loan Interest"
    # 80E
    EDUCATION_LOAN = "education_loan", "Education Loan Interest"
    # 80TTA
    SAVINGS_INTEREST = "savings_interest", "Savings Account Interest"
    # 80G
    DONATION = "donation", "Donation (80G)"
    OTHER = "other", "Other"


class Investment(TimeStampedModel):
    """One tax-saving investment or deduction entry for a financial year."""

    user = models.ForeignKey(
        "accounts.User", on_delete=models.CASCADE, related_name="investments"
    )
    financial_year = models.CharField(max_length=9, db_index=True)
    section = models.CharField(max_length=10, choices=InvestmentSection.choices)
    instrument = models.CharField(
        max_length=30,
        choices=InvestmentInstrument.choices,
        default=InvestmentInstrument.OTHER,
    )
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    date = models.DateField(null=True, blank=True)
    institution = models.CharField(
        max_length=200, blank=True, help_text="Bank, AMC, insurer, etc."
    )
    reference = models.CharField(
        max_length=100, blank=True, help_text="Policy no., folio no., account no."
    )
    notes = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ("-financial_year", "section", "instrument")
        verbose_name = "Investment / deduction"
        verbose_name_plural = "Investments / deductions"

    def __str__(self) -> str:
        return f"{self.section} — {self.get_instrument_display()} Rs.{self.amount}"
