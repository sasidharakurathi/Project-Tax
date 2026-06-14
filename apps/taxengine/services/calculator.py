"""
The explainable tax calculator.

Design rule for the whole product: **the engine never emits a bare number.**
Every figure is accompanied by a :class:`CalculationStep` carrying the formula,
the Income Tax Act section, and a source reference, so the UI/AI can always
answer "how was this calculated?".

All money is :class:`decimal.Decimal`. Slabs, rates, rebates, surcharge, cess
and deduction caps are read from the database via
:class:`~apps.taxengine.repositories.TaxRuleRepository` — nothing here is
hardcoded tax law.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from apps.taxengine.dto import (
    CalculationStep,
    RegimeComparison,
    TaxComputationInput,
    TaxComputationResult,
)
from apps.taxengine.models import FinancialYear, Regime
from apps.taxengine.repositories import TaxRuleRepository

TWO_DP = Decimal("0.01")
RUPEE = Decimal("1")


def _money(value: Decimal) -> Decimal:
    return value.quantize(TWO_DP, rounding=ROUND_HALF_UP)


class UnknownFinancialYear(ValueError):
    """Raised when the requested FY has no configured rules."""


class TaxCalculatorService:
    """Computes a single regime's liability and compares regimes."""

    def __init__(self, repo: TaxRuleRepository | None = None) -> None:
        self.repo = repo or TaxRuleRepository()

    # -- public API --------------------------------------------------------

    def compute(self, data: TaxComputationInput) -> TaxComputationResult:
        fy = self.repo.get_financial_year(data.financial_year)
        if fy is None:
            raise UnknownFinancialYear(
                f"No tax rules configured for FY {data.financial_year}. "
                "Run `manage.py seed_tax_rules` or add them in the admin."
            )

        steps: list[CalculationStep] = []
        assumptions: list[str] = []

        gti = self._gross_total_income(data, fy, steps, assumptions)
        deductions = self._total_deductions(data, fy, steps, assumptions)
        taxable = max(Decimal("0"), gti - deductions)
        # Sec 288A: round taxable income to nearest ₹10.
        taxable = (taxable / 10).quantize(RUPEE, rounding=ROUND_HALF_UP) * 10
        steps.append(
            CalculationStep(
                label="Taxable income",
                amount=taxable,
                formula="Gross total income − total deductions (rounded to ₹10)",
                law_section="Sec 288A",
                source_reference="Income Tax Act, 1961",
            )
        )

        tax_before_rebate = self._slab_tax(taxable, data, fy, steps)
        rebate = self._rebate_87a(taxable, tax_before_rebate, data, fy, steps)
        tax_after_rebate = max(Decimal("0"), tax_before_rebate - rebate)

        surcharge = self._surcharge(taxable, tax_after_rebate, data, fy, steps)
        cess = self._cess(tax_after_rebate + surcharge, fy, steps)

        total = _money(tax_after_rebate + surcharge + cess)
        steps.append(
            CalculationStep(
                label="Total tax payable",
                amount=total,
                formula="(Tax − rebate) + surcharge + cess",
                law_section="—",
                source_reference="Computed",
            )
        )

        return TaxComputationResult(
            regime=data.regime,
            financial_year=data.financial_year,
            gross_total_income=_money(gti),
            total_deductions=_money(deductions),
            taxable_income=_money(taxable),
            tax_before_rebate=_money(tax_before_rebate),
            rebate_87a=_money(rebate),
            surcharge=_money(surcharge),
            cess=_money(cess),
            total_tax=total,
            steps=steps,
            assumptions=assumptions,
            confidence="high",
        )

    def compare_regimes(self, data: TaxComputationInput) -> RegimeComparison:
        """Compute both regimes from the same underlying inputs."""
        old = self.compute(_with_regime(data, Regime.OLD))
        new = self.compute(_with_regime(data, Regime.NEW))
        return RegimeComparison(old=old, new=new)

    # -- income heads ------------------------------------------------------

    def _gross_total_income(
        self,
        data: TaxComputationInput,
        fy: FinancialYear,
        steps: list[CalculationStep],
        assumptions: list[str],
    ) -> Decimal:
        gti = Decimal("0")

        # Salary head (with standard deduction).
        if data.has_salary_income and data.gross_salary > 0:
            std = self.repo.parameter_value(
                fy, "standard_deduction", data.regime, Decimal("0")
            )
            std = min(std, data.gross_salary)
            salary_income = data.gross_salary - std
            steps.append(
                CalculationStep(
                    label="Income from salary",
                    amount=salary_income,
                    detail=f"Gross salary ₹{data.gross_salary:,.0f} − standard deduction ₹{std:,.0f}",
                    formula="Gross salary − standard deduction",
                    law_section="Sec 16(ia)",
                    source_reference="Income Tax Act, 1961",
                )
            )
            gti += salary_income

        # Profession / business head.
        if data.use_presumptive_44ada and data.professional_gross_receipts > 0:
            rate = self.repo.parameter_value(
                fy, "sec44ada_rate", "", Decimal("0.50")
            )
            presumptive = _money(data.professional_gross_receipts * rate)
            steps.append(
                CalculationStep(
                    label="Professional income (presumptive 44ADA)",
                    amount=presumptive,
                    detail=(
                        f"{rate * 100:.0f}% of gross receipts "
                        f"₹{data.professional_gross_receipts:,.0f}"
                    ),
                    formula="Gross receipts × 50%",
                    law_section="Sec 44ADA",
                    source_reference="Income Tax Act, 1961",
                )
            )
            assumptions.append(
                "Presumptive taxation under Sec 44ADA assumes eligible profession "
                "and gross receipts within the prescribed limit."
            )
            gti += presumptive
        elif data.professional_net_income > 0:
            steps.append(
                CalculationStep(
                    label="Professional/business income (regular)",
                    amount=data.professional_net_income,
                    detail="Net profit as per books",
                    formula="Receipts − allowable expenses",
                    law_section="Sec 28–44",
                    source_reference="Income Tax Act, 1961",
                )
            )
            gti += data.professional_net_income

        # Other sources.
        if data.other_income > 0:
            steps.append(
                CalculationStep(
                    label="Income from other sources",
                    amount=data.other_income,
                    detail="Interest and other taxable receipts",
                    law_section="Sec 56",
                    source_reference="Income Tax Act, 1961",
                )
            )
            gti += data.other_income

        steps.append(
            CalculationStep(
                label="Gross total income",
                amount=_money(gti),
                formula="Sum of income from all heads",
                law_section="Sec 14",
                source_reference="Income Tax Act, 1961",
            )
        )
        return gti

    # -- deductions --------------------------------------------------------

    def _total_deductions(
        self,
        data: TaxComputationInput,
        fy: FinancialYear,
        steps: list[CalculationStep],
        assumptions: list[str],
    ) -> Decimal:
        limits = self.repo.deduction_limits(fy)
        is_new = data.regime == Regime.NEW
        total = Decimal("0")

        if is_new:
            assumptions.append(
                "New regime: Chapter VI-A deductions are largely disallowed; "
                "only employer NPS contribution under 80CCD(2) is considered."
            )

        for section, claimed in data.deductions.items():
            if claimed <= 0:
                continue
            limit = limits.get(section)
            if is_new and not (limit and limit.allowed_in_new_regime):
                continue  # disallowed in new regime
            cap = limit.max_amount if (limit and limit.max_amount is not None) else claimed
            allowed = min(claimed, cap)
            total += allowed
            steps.append(
                CalculationStep(
                    label=f"Deduction {section}",
                    amount=allowed,
                    detail=(
                        f"Claimed ₹{claimed:,.0f}"
                        + (f", capped at ₹{cap:,.0f}" if allowed < claimed else "")
                    ),
                    law_section=limit.law_section if limit else section,
                    source_reference=(
                        limit.source_reference if limit else "Income Tax Act, 1961"
                    ),
                )
            )

        # Employer NPS 80CCD(2) — allowed in both regimes.
        if data.employer_nps_80ccd2 > 0:
            total += data.employer_nps_80ccd2
            steps.append(
                CalculationStep(
                    label="Deduction 80CCD(2) — employer NPS",
                    amount=data.employer_nps_80ccd2,
                    detail="Employer contribution to NPS",
                    law_section="Sec 80CCD(2)",
                    source_reference="Income Tax Act, 1961",
                )
            )

        if total > 0:
            steps.append(
                CalculationStep(
                    label="Total deductions (Chapter VI-A)",
                    amount=_money(total),
                    formula="Sum of allowed deductions",
                    law_section="Chapter VI-A",
                    source_reference="Income Tax Act, 1961",
                )
            )
        return total

    # -- slab tax ----------------------------------------------------------

    def _slab_tax(
        self,
        taxable: Decimal,
        data: TaxComputationInput,
        fy: FinancialYear,
        steps: list[CalculationStep],
    ) -> Decimal:
        slabs = self.repo.slabs(fy, data.regime, data.category)
        if not slabs:
            raise UnknownFinancialYear(
                f"No slabs configured for FY {data.financial_year} "
                f"{data.regime}/{data.category}."
            )

        tax = Decimal("0")
        for slab in slabs:
            lower = slab.lower_bound
            upper = slab.upper_bound if slab.upper_bound is not None else taxable
            if taxable <= lower:
                break
            taxed_in_band = min(taxable, upper) - lower
            if taxed_in_band <= 0:
                continue
            band_tax = _money(taxed_in_band * slab.rate_percent / 100)
            tax += band_tax
            band_upper = "∞" if slab.upper_bound is None else f"{slab.upper_bound:,.0f}"
            steps.append(
                CalculationStep(
                    label=f"Slab {slab.lower_bound:,.0f}–{band_upper} @ {slab.rate_percent}%",
                    amount=band_tax,
                    detail=f"₹{taxed_in_band:,.0f} taxed at {slab.rate_percent}%",
                    formula=f"₹{taxed_in_band:,.0f} × {slab.rate_percent}%",
                    law_section="Finance Act — slab rates",
                    source_reference=f"FY {fy.label} slab schedule",
                )
            )

        steps.append(
            CalculationStep(
                label="Tax on income (before rebate)",
                amount=_money(tax),
                formula="Sum of slab-wise tax",
                law_section="Finance Act",
                source_reference=f"FY {fy.label}",
            )
        )
        return tax

    # -- rebate / surcharge / cess ----------------------------------------

    def _rebate_87a(
        self,
        taxable: Decimal,
        tax: Decimal,
        data: TaxComputationInput,
        fy: FinancialYear,
        steps: list[CalculationStep],
    ) -> Decimal:
        income_limit = self.repo.parameter_value(
            fy, "rebate_87a_income_limit", data.regime
        )
        max_rebate = self.repo.parameter_value(
            fy, "rebate_87a_max_amount", data.regime
        )
        if income_limit <= 0:
            return Decimal("0")
        if taxable <= income_limit:
            rebate = min(tax, max_rebate)
            steps.append(
                CalculationStep(
                    label="Rebate u/s 87A",
                    amount=_money(rebate),
                    detail=(
                        f"Taxable income ₹{taxable:,.0f} ≤ ₹{income_limit:,.0f} "
                        f"→ rebate up to ₹{max_rebate:,.0f}"
                    ),
                    formula=f"min(tax, ₹{max_rebate:,.0f})",
                    law_section="Sec 87A",
                    source_reference=f"FY {fy.label}",
                )
            )
            return rebate
        return Decimal("0")

    def _surcharge(
        self,
        taxable: Decimal,
        tax: Decimal,
        data: TaxComputationInput,
        fy: FinancialYear,
        steps: list[CalculationStep],
    ) -> Decimal:
        if tax <= 0:
            return Decimal("0")
        bands = self.repo.surcharge_bands(fy, data.regime)
        applicable_rate = Decimal("0")
        applicable_threshold = Decimal("0")
        for band in bands:
            if taxable > band.income_threshold:
                applicable_rate = band.rate_percent
                applicable_threshold = band.income_threshold
        if applicable_rate <= 0:
            return Decimal("0")
        surcharge = _money(tax * applicable_rate / 100)
        steps.append(
            CalculationStep(
                label=f"Surcharge @ {applicable_rate}%",
                amount=surcharge,
                detail=f"Taxable income exceeds ₹{applicable_threshold:,.0f}",
                formula=f"Tax × {applicable_rate}%",
                law_section="Finance Act — surcharge",
                source_reference=f"FY {fy.label}",
            )
        )
        return surcharge

    def _cess(
        self,
        tax_plus_surcharge: Decimal,
        fy: FinancialYear,
        steps: list[CalculationStep],
    ) -> Decimal:
        rate = self.repo.parameter_value(fy, "cess_rate", "", Decimal("0.04"))
        cess = _money(tax_plus_surcharge * rate)
        if cess > 0:
            steps.append(
                CalculationStep(
                    label=f"Health & Education Cess @ {rate * 100:.0f}%",
                    amount=cess,
                    detail="On tax plus surcharge",
                    formula=f"(Tax + surcharge) × {rate * 100:.0f}%",
                    law_section="Finance Act — cess",
                    source_reference=f"FY {fy.label}",
                )
            )
        return cess


def _with_regime(data: TaxComputationInput, regime: str) -> TaxComputationInput:
    """Return a copy of ``data`` with the regime swapped (frozen dataclass)."""
    from dataclasses import replace

    return replace(data, regime=regime)
