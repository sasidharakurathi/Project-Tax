"""
Seed configurable tax law for FY 2024-25, FY 2025-26, and FY 2026-27 (both regimes).

This is the canonical example of "tax law as data". Re-running is idempotent
(``update_or_create``). When the next Finance Act lands, an admin updates these
rows (or adds a new FY) — no application code changes.

Figures sourced from the Finance Act 2024 (FY 2024-25), Finance Act 2025
(FY 2025-26), and Finance Act 2026 (FY 2026-27). Budget 2026 made no changes
to income tax slabs or rebates; FY 2026-27 rules are identical to FY 2025-26.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.taxengine.models import (
    DeductionLimit,
    FinancialYear,
    Regime,
    SurchargeBand,
    TaxParameter,
    TaxpayerCategory,
    TaxSlab,
)

D = Decimal


# (lower, upper|None, rate)
NEW_SLABS_2024_25 = [
    (0, 300000, 0), (300000, 700000, 5), (700000, 1000000, 10),
    (1000000, 1200000, 15), (1200000, 1500000, 20), (1500000, None, 30),
]
NEW_SLABS_2025_26 = [
    (0, 400000, 0), (400000, 800000, 5), (800000, 1200000, 10),
    (1200000, 1600000, 15), (1600000, 2000000, 20),
    (2000000, 2400000, 25), (2400000, None, 30),
]
OLD_SLABS_GENERAL = [
    (0, 250000, 0), (250000, 500000, 5), (500000, 1000000, 20), (1000000, None, 30),
]
OLD_SLABS_SENIOR = [
    (0, 300000, 0), (300000, 500000, 5), (500000, 1000000, 20), (1000000, None, 30),
]
OLD_SLABS_SUPER_SENIOR = [
    (0, 500000, 0), (500000, 1000000, 20), (1000000, None, 30),
]

OLD_SURCHARGE = [(5000000, 10), (10000000, 15), (20000000, 25), (50000000, 37)]
NEW_SURCHARGE = [(5000000, 10), (10000000, 15), (20000000, 25)]  # capped at 25%

DEDUCTIONS = [
    ("80C", "Life insurance, PPF, ELSS, EPF, principal repayment", 150000, False, "Sec 80C"),
    ("80CCD1B", "Additional NPS contribution", 50000, False, "Sec 80CCD(1B)"),
    ("80CCD2", "Employer NPS contribution", None, True, "Sec 80CCD(2)"),
    ("80D", "Health insurance premium", 25000, False, "Sec 80D"),
    ("80TTA", "Savings account interest", 10000, False, "Sec 80TTA"),
    ("80E", "Education loan interest", None, False, "Sec 80E"),
    ("80G", "Donations", None, False, "Sec 80G"),
    ("24B", "Home loan interest (self-occupied)", 200000, False, "Sec 24(b)"),
]


class Command(BaseCommand):
    help = "Seed FY 2024-25, FY 2025-26, and FY 2026-27 tax slabs, rates, rebates and limits."

    @transaction.atomic
    def handle(self, *args: object, **options: object) -> None:
        fy_2024 = self._fy("2024-25", "2025-26", date(2024, 4, 1), date(2025, 3, 31))
        fy_2025 = self._fy("2025-26", "2026-27", date(2025, 4, 1), date(2026, 3, 31))
        fy_2026 = self._fy("2026-27", "2027-28", date(2026, 4, 1), date(2027, 3, 31))

        # --- FY 2024-25 ---
        self._slabs(fy_2024, Regime.NEW, NEW_SLABS_2024_25)
        self._old_regime_slabs(fy_2024)
        self._surcharge(fy_2024, Regime.OLD, OLD_SURCHARGE)
        self._surcharge(fy_2024, Regime.NEW, NEW_SURCHARGE)
        self._params(
            fy_2024,
            std_new=75000, std_old=50000,
            rebate_new=(700000, 25000), rebate_old=(500000, 12500),
        )
        self._deductions(fy_2024)

        # --- FY 2025-26 ---
        self._slabs(fy_2025, Regime.NEW, NEW_SLABS_2025_26)
        self._old_regime_slabs(fy_2025)
        self._surcharge(fy_2025, Regime.OLD, OLD_SURCHARGE)
        self._surcharge(fy_2025, Regime.NEW, NEW_SURCHARGE)
        self._params(
            fy_2025,
            std_new=75000, std_old=50000,
            rebate_new=(1200000, 60000), rebate_old=(500000, 12500),
        )
        self._deductions(fy_2025)

        # --- FY 2026-27 ---
        # Budget 2026 made no changes to income tax slabs or rebates.
        self._slabs(fy_2026, Regime.NEW, NEW_SLABS_2025_26)
        self._old_regime_slabs(fy_2026)
        self._surcharge(fy_2026, Regime.OLD, OLD_SURCHARGE)
        self._surcharge(fy_2026, Regime.NEW, NEW_SURCHARGE)
        self._params(
            fy_2026,
            std_new=75000, std_old=50000,
            rebate_new=(1200000, 60000), rebate_old=(500000, 12500),
        )
        self._deductions(fy_2026)

        self.stdout.write(
            self.style.SUCCESS("Seeded tax rules for FY 2024-25, FY 2025-26, and FY 2026-27.")
        )

    # -- helpers -----------------------------------------------------------

    def _fy(self, label: str, ay: str, start: date, end: date) -> FinancialYear:
        fy, _ = FinancialYear.objects.update_or_create(
            label=label,
            defaults={"assessment_year": ay, "starts_on": start, "ends_on": end},
        )
        return fy

    def _slabs(self, fy: FinancialYear, regime: str, slabs: list) -> None:
        # New regime: same slabs for all age categories.
        for category in TaxpayerCategory.values if regime == Regime.NEW else [TaxpayerCategory.GENERAL]:
            self._write_slabs(fy, regime, category, slabs)

    def _old_regime_slabs(self, fy: FinancialYear) -> None:
        self._write_slabs(fy, Regime.OLD, TaxpayerCategory.GENERAL, OLD_SLABS_GENERAL)
        self._write_slabs(fy, Regime.OLD, TaxpayerCategory.SENIOR, OLD_SLABS_SENIOR)
        self._write_slabs(fy, Regime.OLD, TaxpayerCategory.SUPER_SENIOR, OLD_SLABS_SUPER_SENIOR)

    def _write_slabs(self, fy: FinancialYear, regime: str, category: str, slabs: list) -> None:
        TaxSlab.objects.filter(financial_year=fy, regime=regime, category=category).delete()
        for lower, upper, rate in slabs:
            TaxSlab.objects.create(
                financial_year=fy, regime=regime, category=category,
                lower_bound=D(lower),
                upper_bound=None if upper is None else D(upper),
                rate_percent=D(rate),
            )

    def _surcharge(self, fy: FinancialYear, regime: str, bands: list) -> None:
        SurchargeBand.objects.filter(financial_year=fy, regime=regime).delete()
        for threshold, rate in bands:
            SurchargeBand.objects.create(
                financial_year=fy, regime=regime,
                income_threshold=D(threshold), rate_percent=D(rate),
            )

    def _params(
        self, fy: FinancialYear, *, std_new: int, std_old: int,
        rebate_new: tuple[int, int], rebate_old: tuple[int, int],
    ) -> None:
        def put(key: str, value, regime: str = "", section: str = "", src: str = "") -> None:
            TaxParameter.objects.update_or_create(
                financial_year=fy, regime=regime, key=key,
                defaults={
                    "value": D(value), "law_section": section,
                    "source_reference": src or f"Finance Act for FY {fy.label}",
                },
            )

        put("standard_deduction", std_new, Regime.NEW, "Sec 16(ia)")
        put("standard_deduction", std_old, Regime.OLD, "Sec 16(ia)")
        put("rebate_87a_income_limit", rebate_new[0], Regime.NEW, "Sec 87A")
        put("rebate_87a_max_amount", rebate_new[1], Regime.NEW, "Sec 87A")
        put("rebate_87a_income_limit", rebate_old[0], Regime.OLD, "Sec 87A")
        put("rebate_87a_max_amount", rebate_old[1], Regime.OLD, "Sec 87A")
        put("cess_rate", "0.04", "", "Finance Act — cess")
        put("sec44ada_rate", "0.50", "", "Sec 44ADA")
        put("sec44ada_turnover_limit", 7500000, "", "Sec 44ADA")
        put("gst_registration_threshold_services", 2000000, "", "CGST Act Sec 22")
        put("gst_registration_threshold_goods", 4000000, "", "CGST Act Sec 22")

    def _deductions(self, fy: FinancialYear) -> None:
        for section, label, cap, in_new, law in DEDUCTIONS:
            DeductionLimit.objects.update_or_create(
                financial_year=fy, section=section,
                defaults={
                    "label": label,
                    "max_amount": None if cap is None else D(cap),
                    "allowed_in_new_regime": in_new,
                    "law_section": law,
                    "source_reference": f"Income Tax Act, 1961 (FY {fy.label})",
                },
            )
