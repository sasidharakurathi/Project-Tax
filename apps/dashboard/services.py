"""
Dashboard aggregation service.

Builds the Financial-Year Overview the UI renders. Phase 1 wires real income
and expense totals from the banking bounded context. The tax estimate is a
quick comparison run using the tax engine (both regimes) if enough data exists.

When Phase 2 lands (income / investments apps), only the private
``_aggregate_*`` methods change — the view and template contract stays the same.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

logger = logging.getLogger(__name__)


@dataclass
class DashboardOverview:
    financial_year: str
    assessment_year: str

    total_income: Decimal = Decimal("0")
    salary_income: Decimal = Decimal("0")
    freelance_income: Decimal = Decimal("0")
    other_income: Decimal = Decimal("0")
    total_expenses: Decimal = Decimal("0")
    net_savings: Decimal = Decimal("0")

    estimated_tax_liability: Decimal = Decimal("0")
    estimated_tax_refund: Decimal = Decimal("0")
    tax_saved: Decimal = Decimal("0")
    recommended_regime: str = "—"

    gst_status: str = "Not applicable"
    advance_tax_status: str = "No dues estimated"

    financial_health_score: int = 0
    upcoming_deadlines: list[dict] = field(default_factory=list)
    missing_documents: list[str] = field(default_factory=list)
    compliance_alerts: list[str] = field(default_factory=list)

    has_financial_data: bool = False


def current_financial_year(today: date | None = None) -> tuple[str, str]:
    """Return (FY label, AY label) for the given date (India: Apr–Mar)."""
    today = today or date.today()
    start_year = today.year if today.month >= 4 else today.year - 1
    fy = f"{start_year}-{str(start_year + 1)[-2:]}"
    ay = f"{start_year + 1}-{str(start_year + 2)[-2:]}"
    return fy, ay


class DashboardService:
    """Assembles :class:`DashboardOverview` for a user."""

    def build_overview(self, user, *, today: date | None = None) -> DashboardOverview:  # noqa: ANN001
        fy, ay = current_financial_year(today)
        overview = DashboardOverview(financial_year=fy, assessment_year=ay)
        overview.upcoming_deadlines = self._deadlines(fy)

        if user is None or not user.is_authenticated:
            overview.compliance_alerts = ["Log in to see your financial overview."]
            return overview

        self._aggregate_banking(user, fy, overview)
        self._fill_missing_docs(user, overview)
        self._compute_health_score(overview)
        return overview

    # -- data aggregation --------------------------------------------------

    def _aggregate_banking(self, user, fy: str, overview: DashboardOverview) -> None:
        """Pull credit/debit totals from the banking app for the active FY."""
        try:
            from django.db.models import Sum

            from apps.banking.models import BankTransaction

            qs = BankTransaction.objects.filter(
                account__user=user,
                financial_year=fy,
            )

            totals = qs.aggregate(
                total_credit=Sum("credit"),
                total_debit=Sum("debit"),
            )
            total_credit = totals["total_credit"] or Decimal("0")
            total_debit = totals["total_debit"] or Decimal("0")

            if total_credit == 0 and total_debit == 0:
                overview.compliance_alerts = [
                    "Connect a bank statement or add salary details to begin analysis.",
                ]
                overview.missing_documents = ["Form 16", "Form 26AS", "AIS"]
                return

            overview.has_financial_data = True

            # Income breakdown by category type.
            income_qs = qs.filter(category__category_type="income")
            salary_qs = income_qs.filter(category__slug="salary")
            freelance_qs = income_qs.filter(category__slug__in=["freelance-income"])

            overview.salary_income = (
                salary_qs.aggregate(s=Sum("credit"))["s"] or Decimal("0")
            )
            overview.freelance_income = (
                freelance_qs.aggregate(s=Sum("credit"))["s"] or Decimal("0")
            )

            # Remaining credit as "other income" (interest, dividends, etc.)
            other_income_credit = (
                income_qs.exclude(
                    category__slug__in=["salary", "freelance-income"]
                ).aggregate(s=Sum("credit"))["s"]
                or Decimal("0")
            )
            # Non-categorized credits that look like income.
            uncategorized_credit = (
                qs.filter(category__isnull=True).aggregate(s=Sum("credit"))["s"]
                or Decimal("0")
            )

            overview.other_income = other_income_credit + uncategorized_credit
            overview.total_income = (
                overview.salary_income + overview.freelance_income + overview.other_income
            )
            overview.total_expenses = (
                qs.filter(category__category_type="expense").aggregate(s=Sum("debit"))["s"]
                or Decimal("0")
            )
            overview.net_savings = overview.total_income - overview.total_expenses

            self._estimate_tax(user, fy, overview)

        except Exception:
            # Unexpected failure (DB error, bad data, etc.) — log it so it's
            # not silently lost, but keep the dashboard usable for the user.
            logger.exception("Dashboard banking aggregation failed for user %s", user.pk)
            overview.compliance_alerts = [
                "Connect a bank statement or add salary details to begin analysis.",
            ]

    def _estimate_tax(self, user, fy: str, overview: DashboardOverview) -> None:
        """Quick tax estimate using the engine; both regimes, best wins."""
        from apps.taxengine.dto import TaxComputationInput
        from apps.taxengine.services.calculator import (
            TaxCalculatorService,
            UnknownFinancialYear,
        )

        data = TaxComputationInput(
            financial_year=fy,
            regime="new",
            gross_salary=overview.salary_income,
            has_salary_income=overview.salary_income > 0,
            professional_net_income=overview.freelance_income,
            other_income=overview.other_income,
        )
        svc = TaxCalculatorService()
        try:
            comparison = svc.compare_regimes(data)
        except UnknownFinancialYear:
            # Tax rules not seeded for this FY yet — skip the estimate silently.
            return
        best = (
            comparison.new
            if comparison.new.total_tax <= comparison.old.total_tax
            else comparison.old
        )
        overview.estimated_tax_liability = best.total_tax
        overview.recommended_regime = best.regime
        savings = comparison.savings
        if savings > 0:
            overview.tax_saved = savings

    def _fill_missing_docs(self, user, overview: DashboardOverview) -> None:
        from apps.documents.models import Document, DocumentStatus, DocumentType

        done_types = set(
            Document.objects.filter(
                user=user, status=DocumentStatus.DONE
            ).values_list("doc_type", flat=True)
        )
        missing = []
        if DocumentType.FORM16 not in done_types:
            missing.append("Form 16")
        if DocumentType.FORM26AS not in done_types:
            missing.append("Form 26AS")
        if DocumentType.AIS not in done_types:
            missing.append("AIS")
        overview.missing_documents = missing

    def _compute_health_score(self, overview: DashboardOverview) -> int:
        score = 0
        if overview.total_income > 0:
            score += 30
        if overview.total_expenses > 0:
            score += 10
        if not overview.missing_documents:
            score += 20
        if overview.net_savings > overview.total_income * Decimal("0.2"):
            score += 20  # saving >20% of income
        if overview.estimated_tax_liability > 0:
            score += 20  # at least an estimate exists
        overview.financial_health_score = min(score, 100)
        return score

    # -- static data -------------------------------------------------------

    def _deadlines(self, fy: str) -> list[dict]:
        return [
            {"label": "Advance Tax — 1st installment (15%)", "due": "15 Jun"},
            {"label": "Advance Tax — 2nd installment (45%)", "due": "15 Sep"},
            {"label": "Advance Tax — 3rd installment (75%)", "due": "15 Dec"},
            {"label": "Advance Tax — 4th installment (100%)", "due": "15 Mar"},
            {"label": "ITR filing (non-audit)", "due": "31 Jul"},
        ]
