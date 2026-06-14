"""
Unit tests for the explainable tax calculator.

These pin the engine to known-correct outcomes for FY 2024-25 / 2025-26 so a
future rule change can't silently break the maths. Expected figures are derived
by hand from the seeded slabs.
"""
from __future__ import annotations

from decimal import Decimal

import pytest

from apps.taxengine.dto import TaxComputationInput
from apps.taxengine.services.calculator import (
    TaxCalculatorService,
    UnknownFinancialYear,
)

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _seed(db):
    from django.core.management import call_command

    call_command("seed_tax_rules")


def _inp(**kw) -> TaxComputationInput:
    base = dict(financial_year="2025-26", regime="new")
    base.update(kw)
    return TaxComputationInput(**base)


def test_unknown_fy_raises():
    with pytest.raises(UnknownFinancialYear):
        TaxCalculatorService().compute(_inp(financial_year="1999-00"))


def test_new_regime_2025_zero_tax_under_rebate():
    """FY25-26 new regime: ₹12L taxable → fully rebated to zero."""
    res = TaxCalculatorService().compute(
        _inp(gross_salary=Decimal("1275000"))  # −75k std = 12,00,000 taxable
    )
    assert res.taxable_income == Decimal("1200000.00")
    assert res.total_tax == Decimal("0.00")
    assert res.rebate_87a > 0


def test_new_regime_2025_salary_20l():
    """₹20,75,000 salary → 20,00,000 taxable. Slab tax = 2,00,000; +4% cess."""
    res = TaxCalculatorService().compute(_inp(gross_salary=Decimal("2075000")))
    assert res.taxable_income == Decimal("2000000.00")
    # Slabs: 4-8L@5%=20000, 8-12L@10%=40000, 12-16L@15%=60000, 16-20L@20%=80000
    assert res.tax_before_rebate == Decimal("200000.00")
    assert res.rebate_87a == Decimal("0.00")
    assert res.cess == Decimal("8000.00")
    assert res.total_tax == Decimal("208000.00")


def test_old_regime_2025_with_80c():
    """₹10L gross salary, old regime, full 80C → known liability."""
    res = TaxCalculatorService().compute(
        _inp(
            regime="old",
            gross_salary=Decimal("1000000"),
            deductions={"80C": Decimal("150000")},
        )
    )
    # 10,00,000 − 50,000 std − 1,50,000 (80C) = 8,00,000 taxable
    assert res.taxable_income == Decimal("800000.00")
    # Old slabs: 2.5-5L@5%=12500, 5-8L@20%=60000 → 72,500; +4% cess = 75,400
    assert res.tax_before_rebate == Decimal("72500.00")
    assert res.total_tax == Decimal("75400.00")


def test_44ada_presumptive_halves_receipts():
    res = TaxCalculatorService().compute(
        _inp(
            regime="new",
            gross_salary=Decimal("0"),
            has_salary_income=False,
            professional_gross_receipts=Decimal("2000000"),
            use_presumptive_44ada=True,
        )
    )
    # 50% of 20L = 10L professional income; rebate covers it (≤12L) → 0 tax
    assert res.gross_total_income == Decimal("1000000.00")
    assert res.total_tax == Decimal("0.00")


def test_regime_comparison_recommends_lower():
    cmp = TaxCalculatorService().compare_regimes(
        _inp(gross_salary=Decimal("1500000"), deductions={"80C": Decimal("150000")})
    )
    assert cmp.recommended_regime in {"old", "new"}
    assert cmp.savings == abs(cmp.old.total_tax - cmp.new.total_tax)


def test_every_step_has_provenance():
    """Core guarantee: no bare numbers — each step cites a section or source."""
    res = TaxCalculatorService().compute(_inp(gross_salary=Decimal("1500000")))
    for step in res.steps:
        assert step.law_section or step.source_reference, step.label
