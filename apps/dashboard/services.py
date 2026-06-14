"""
Dashboard aggregation service.

Builds the Financial-Year Overview the UI renders. Income/expense/investment
bounded contexts are scaffolded incrementally; until they exist this service
returns a structurally-complete overview with zeroed figures and a
``has_financial_data`` flag so the template can show an onboarding state.

When those modules land, only the private ``_aggregate_*`` methods change — the
view and template contract stays the same.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal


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

        # Standard statutory deadlines for the FY (data, not hardcoded UI).
        overview.upcoming_deadlines = self._deadlines(fy)

        # Until income modules exist there is nothing to aggregate yet.
        overview.compliance_alerts = [
            "Connect a bank statement or add salary details to begin analysis.",
        ]
        overview.missing_documents = ["Form 16", "Form 26AS", "AIS"]
        return overview

    def _deadlines(self, fy: str) -> list[dict]:
        # Advance-tax installments and ITR dates (illustrative; configurable later).
        return [
            {"label": "Advance Tax — 1st installment (15%)", "due": "15 Jun"},
            {"label": "Advance Tax — 2nd installment (45%)", "due": "15 Sep"},
            {"label": "Advance Tax — 3rd installment (75%)", "due": "15 Dec"},
            {"label": "Advance Tax — 4th installment (100%)", "due": "15 Mar"},
            {"label": "ITR filing (non-audit)", "due": "31 Jul"},
        ]
