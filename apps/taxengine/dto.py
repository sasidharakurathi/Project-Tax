"""
Plain data-transfer objects for the tax calculation pipeline.

Using dataclasses (not ORM models) keeps the calculation engine pure and
unit-testable in isolation from the database.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal


@dataclass(frozen=True)
class TaxComputationInput:
    """Everything the engine needs to compute one regime's liability."""

    financial_year: str                       # e.g. "2025-26"
    regime: str                               # "old" | "new"
    category: str = "general"                 # general | senior | super_senior

    gross_salary: Decimal = Decimal("0")
    has_salary_income: bool = True            # gates the standard deduction

    professional_gross_receipts: Decimal = Decimal("0")
    use_presumptive_44ada: bool = False
    professional_net_income: Decimal = Decimal("0")  # used when not presumptive

    other_income: Decimal = Decimal("0")      # interest, etc.

    # Chapter VI-A deduction amounts the user has invested/spent, keyed by
    # section, e.g. {"80C": 150000, "80D": 25000, "80CCD1B": 50000}.
    deductions: dict[str, Decimal] = field(default_factory=dict)
    employer_nps_80ccd2: Decimal = Decimal("0")  # survives in new regime


@dataclass
class CalculationStep:
    """One explainable line in the computation, with its legal provenance."""

    label: str
    amount: Decimal
    detail: str = ""
    formula: str = ""
    law_section: str = ""
    source_reference: str = ""

    def to_dict(self) -> dict[str, str]:
        return {
            "label": self.label,
            "amount": f"{self.amount:.2f}",
            "detail": self.detail,
            "formula": self.formula,
            "law_section": self.law_section,
            "source_reference": self.source_reference,
        }


@dataclass
class TaxComputationResult:
    """The full, explainable output of a single-regime computation."""

    regime: str
    financial_year: str
    gross_total_income: Decimal
    total_deductions: Decimal
    taxable_income: Decimal
    tax_before_rebate: Decimal
    rebate_87a: Decimal
    surcharge: Decimal
    cess: Decimal
    total_tax: Decimal
    steps: list[CalculationStep] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    confidence: str = "high"

    @property
    def effective_rate_percent(self) -> Decimal:
        if self.gross_total_income <= 0:
            return Decimal("0")
        return (self.total_tax / self.gross_total_income * 100).quantize(Decimal("0.01"))

    def to_dict(self) -> dict[str, object]:
        return {
            "regime": self.regime,
            "financial_year": self.financial_year,
            "gross_total_income": f"{self.gross_total_income:.2f}",
            "total_deductions": f"{self.total_deductions:.2f}",
            "taxable_income": f"{self.taxable_income:.2f}",
            "tax_before_rebate": f"{self.tax_before_rebate:.2f}",
            "rebate_87a": f"{self.rebate_87a:.2f}",
            "surcharge": f"{self.surcharge:.2f}",
            "cess": f"{self.cess:.2f}",
            "total_tax": f"{self.total_tax:.2f}",
            "effective_rate_percent": f"{self.effective_rate_percent:.2f}",
            "confidence": self.confidence,
            "assumptions": self.assumptions,
            "steps": [s.to_dict() for s in self.steps],
        }


@dataclass
class RegimeComparison:
    """Side-by-side of both regimes with a recommendation."""

    old: TaxComputationResult
    new: TaxComputationResult

    @property
    def recommended_regime(self) -> str:
        return "new" if self.new.total_tax <= self.old.total_tax else "old"

    @property
    def savings(self) -> Decimal:
        return abs(self.old.total_tax - self.new.total_tax)
