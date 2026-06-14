"""Repositories that load configurable tax law for a financial year."""
from __future__ import annotations

from decimal import Decimal

from apps.core.repositories import BaseRepository
from apps.taxengine.models import (
    DeductionLimit,
    FinancialYear,
    SurchargeBand,
    TaxParameter,
    TaxSlab,
)


class TaxRuleRepository(BaseRepository[FinancialYear]):
    """Read access to all configurable rules for a given FY/regime."""

    model = FinancialYear

    def get_financial_year(self, label: str) -> FinancialYear | None:
        return self.model._default_manager.filter(label=label).first()

    def slabs(self, fy: FinancialYear, regime: str, category: str) -> list[TaxSlab]:
        return list(
            TaxSlab.objects.filter(
                financial_year=fy, regime=regime, category=category
            ).order_by("lower_bound")
        )

    def surcharge_bands(self, fy: FinancialYear, regime: str) -> list[SurchargeBand]:
        return list(
            SurchargeBand.objects.filter(
                financial_year=fy, regime=regime
            ).order_by("income_threshold")
        )

    def parameter(
        self, fy: FinancialYear, key: str, regime: str = "", default: Decimal | None = None
    ) -> TaxParameter | None:
        """
        Resolve a parameter, preferring a regime-specific row over the
        regime-agnostic (blank) one.
        """
        qs = TaxParameter.objects.filter(financial_year=fy, key=key)
        specific = qs.filter(regime=regime).first() if regime else None
        return specific or qs.filter(regime="").first() or qs.first()

    def parameter_value(
        self, fy: FinancialYear, key: str, regime: str = "", default: Decimal = Decimal("0")
    ) -> Decimal:
        param = self.parameter(fy, key, regime)
        return param.value if param is not None else default

    def deduction_limits(self, fy: FinancialYear) -> dict[str, DeductionLimit]:
        return {
            dl.section: dl
            for dl in DeductionLimit.objects.filter(financial_year=fy)
        }
