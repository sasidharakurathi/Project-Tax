"""Deduction and investment tools — 80C, 80D, NPS, home loan interest etc."""
from __future__ import annotations

from decimal import Decimal

from apps.aiassistant.tools.base import ToolResult
from apps.aiassistant.tools.registry import tool

_ZERO = Decimal("0")


@tool(
    name="get_investments_summary",
    description=(
        "Get the user's tax-saving investments and deductions by section for a financial year. "
        "Shows amount invested per section, the statutory limit, and remaining headroom. "
        "Covers 80C, 80CCD(1B), 80D, 24B, 80E, 80TTA, 80G."
    ),
    parameters={
        "type": "object",
        "properties": {
            "financial_year": {
                "type": "string",
                "description": "Financial year in format YYYY-YY, e.g. 2025-26",
            }
        },
        "required": ["financial_year"],
    },
)
def get_investments_summary(user, financial_year: str) -> ToolResult:
    from django.db.models import Sum
    from apps.investments.models import Investment, InvestmentSection
    from apps.taxengine.repositories import TaxRuleRepository

    repo = TaxRuleRepository()
    fy_obj = repo.get_financial_year(financial_year)
    db_limits = repo.deduction_limits(fy_obj) if fy_obj else {}

    totals_qs = (
        Investment.objects.filter(user=user, financial_year=financial_year)
        .values("section")
        .annotate(total=Sum("amount"))
    )
    section_totals: dict[str, Decimal] = {
        row["section"]: row["total"] or _ZERO for row in totals_qs
    }

    sections = []
    total_invested = _ZERO
    total_potential_deduction = _ZERO

    for section_val, section_label in InvestmentSection.choices:
        invested = section_totals.get(section_val, _ZERO)
        limit_obj = db_limits.get(section_val)
        limit = float(limit_obj.max_amount) if limit_obj and limit_obj.max_amount else None
        headroom = max(0.0, limit - float(invested)) if limit else None
        total_invested += invested
        if limit:
            total_potential_deduction += Decimal(str(min(float(invested), limit)))
        else:
            total_potential_deduction += invested

        sections.append({
            "section": section_val,
            "label": section_label,
            "invested": float(invested),
            "limit": limit,
            "headroom": headroom,
            "utilisation_pct": int(float(invested) / limit * 100) if limit and limit > 0 else 0,
        })

    return ToolResult(
        data={
            "sections": sections,
            "total_invested": float(total_invested),
            "total_deduction_claimed": float(total_potential_deduction),
            "financial_year": financial_year,
        },
        summary=(
            f"Total investments FY {financial_year}: Rs.{total_invested:,.0f} "
            f"yielding Rs.{total_potential_deduction:,.0f} in deductions. "
            + _headroom_alerts(sections)
        ),
    )


@tool(
    name="get_deduction_headroom",
    description=(
        "Get how much more a user can invest in a specific deduction section to maximise tax savings. "
        "Returns current amount, statutory limit, and exact rupee headroom remaining."
    ),
    parameters={
        "type": "object",
        "properties": {
            "financial_year": {
                "type": "string",
                "description": "Financial year in format YYYY-YY, e.g. 2025-26",
            },
            "section": {
                "type": "string",
                "description": "Section code, e.g. 80C, 80D, 80CCD1B, 24B, 80E, 80TTA, 80G",
            },
        },
        "required": ["financial_year", "section"],
    },
)
def get_deduction_headroom(user, financial_year: str, section: str) -> ToolResult:
    from django.db.models import Sum
    from apps.investments.models import Investment
    from apps.taxengine.repositories import TaxRuleRepository

    section = section.replace("(", "").replace(")", "").upper()

    repo = TaxRuleRepository()
    fy_obj = repo.get_financial_year(financial_year)
    db_limits = repo.deduction_limits(fy_obj) if fy_obj else {}

    invested_agg = (
        Investment.objects.filter(user=user, financial_year=financial_year, section=section)
        .aggregate(total=Sum("amount"))
    )
    invested = float(invested_agg["total"] or _ZERO)

    limit_obj = db_limits.get(section)
    limit = float(limit_obj.max_amount) if limit_obj and limit_obj.max_amount else None
    headroom = max(0.0, limit - invested) if limit is not None else None

    return ToolResult(
        data={
            "section": section,
            "invested": invested,
            "limit": limit,
            "headroom": headroom,
            "financial_year": financial_year,
        },
        summary=(
            f"Section {section}: Rs.{invested:,.0f} invested"
            + (f" of Rs.{limit:,.0f} limit — Rs.{headroom:,.0f} remaining headroom." if limit else ".")
        ),
    )


def _headroom_alerts(sections: list[dict]) -> str:
    alerts = []
    for s in sections:
        if s["limit"] and s["headroom"] and s["headroom"] > 0 and s["utilisation_pct"] < 100:
            alerts.append(f"{s['section']}: Rs.{s['headroom']:,.0f} unused")
    return "Unused headroom: " + ", ".join(alerts) if alerts else "All limits fully utilised."
