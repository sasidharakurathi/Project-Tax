"""Tax computation tools — regime comparison, TDS reconciliation, advance tax."""
from __future__ import annotations

from decimal import Decimal

from apps.aiassistant.tools.base import ToolResult
from apps.aiassistant.tools.registry import tool

_ZERO = Decimal("0")


@tool(
    name="compare_tax_regimes",
    description=(
        "Compare old vs new tax regime for the user using their actual income and investments. "
        "Returns tax under each regime, the saving, and a recommendation. "
        "This is the primary tool for 'which regime is better for me?' questions."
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
def compare_tax_regimes(user, financial_year: str) -> ToolResult:
    from datetime import date
    from apps.dashboard.services import DashboardService
    from apps.taxengine.dto import TaxComputationInput
    from apps.taxengine.services.calculator import TaxCalculatorService, UnknownFinancialYear

    svc = DashboardService()
    fy_year = int(financial_year[:4])
    overview = svc.build_overview(user, today=date(fy_year, 10, 1))

    if not overview.has_financial_data:
        return ToolResult(
            data=None,
            summary="No income data found. Add salary records or upload a bank statement first.",
        )

    inp = TaxComputationInput(
        financial_year=financial_year,
        regime="new",
        gross_salary=overview.salary_income,
        has_salary_income=overview.salary_income > 0,
        professional_net_income=overview.freelance_income,
        other_income=overview.other_income,
        deductions=overview.deductions,
    )

    calc = TaxCalculatorService()
    try:
        comparison = calc.compare_regimes(inp)
    except UnknownFinancialYear:
        return ToolResult(
            data=None,
            summary=f"Tax rules for FY {financial_year} not found. Run seed_tax_rules first.",
            error="unknown_fy",
        )

    new_r = comparison.new
    old_r = comparison.old
    recommended = "new" if new_r.total_tax <= old_r.total_tax else "old"
    saving = abs(comparison.savings)

    return ToolResult(
        data={
            "new_regime": {
                "total_tax": float(new_r.total_tax),
                "taxable_income": float(new_r.taxable_income),
                "steps": [
                    {"label": s.label, "amount": float(s.amount)}
                    for s in new_r.steps
                ],
            },
            "old_regime": {
                "total_tax": float(old_r.total_tax),
                "taxable_income": float(old_r.taxable_income),
                "steps": [
                    {"label": s.label, "amount": float(s.amount)}
                    for s in old_r.steps
                ],
            },
            "recommended_regime": recommended,
            "saving": float(saving),
            "gross_income": float(overview.total_income),
            "total_deductions": sum(float(v) for v in overview.deductions.values()),
        },
        summary=(
            f"New regime tax: Rs.{new_r.total_tax:,.0f} | "
            f"Old regime tax: Rs.{old_r.total_tax:,.0f}. "
            f"Recommended: {recommended.upper()} regime — saves Rs.{saving:,.0f}."
        ),
    )


@tool(
    name="get_tds_reconciliation",
    description=(
        "Reconcile TDS already deducted against estimated tax liability. "
        "Shows if the user has a refund coming or additional tax to pay."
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
def get_tds_reconciliation(user, financial_year: str) -> ToolResult:
    from datetime import date
    from apps.dashboard.services import DashboardService

    svc = DashboardService()
    fy_year = int(financial_year[:4])
    overview = svc.build_overview(user, today=date(fy_year, 10, 1))

    tds = overview.total_tds_deducted
    liability = overview.estimated_tax_liability
    balance = tds - liability

    if balance > 0:
        status = "refund"
        msg = f"Estimated REFUND of Rs.{balance:,.0f} — TDS exceeds liability."
    elif balance < 0:
        status = "dues"
        msg = f"Additional tax DUE of Rs.{abs(balance):,.0f} — TDS falls short."
    else:
        status = "balanced"
        msg = "TDS exactly matches estimated liability — no refund or dues."

    return ToolResult(
        data={
            "tds_deducted": float(tds),
            "estimated_liability": float(liability),
            "balance": float(balance),
            "status": status,
            "financial_year": financial_year,
        },
        summary=msg,
    )


@tool(
    name="get_advance_tax_schedule",
    description=(
        "Calculate advance tax installments for the current financial year "
        "based on the user's estimated income and TDS. Returns amount due per installment "
        "and whether any installment is overdue."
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
def get_advance_tax_schedule(user, financial_year: str) -> ToolResult:
    from datetime import date
    from apps.dashboard.services import DashboardService

    svc = DashboardService()
    fy_year = int(financial_year[:4])
    overview = svc.build_overview(user, today=date(fy_year, 10, 1))

    liability = overview.estimated_tax_liability
    tds = overview.total_tds_deducted
    advance_tax_needed = max(_ZERO, liability - tds)

    if advance_tax_needed < Decimal("10000"):
        return ToolResult(
            data={"advance_tax_needed": 0, "installments": []},
            summary=(
                f"No advance tax needed for FY {financial_year}. "
                f"Estimated balance after TDS is Rs.{advance_tax_needed:,.0f} "
                f"(below Rs.10,000 threshold)."
            ),
        )

    installments = [
        {"due_date": f"15 Jun {fy_year}", "cumulative_pct": 15, "amount": float(advance_tax_needed * Decimal("0.15"))},
        {"due_date": f"15 Sep {fy_year}", "cumulative_pct": 45, "amount": float(advance_tax_needed * Decimal("0.30"))},
        {"due_date": f"15 Dec {fy_year}", "cumulative_pct": 75, "amount": float(advance_tax_needed * Decimal("0.30"))},
        {"due_date": f"15 Mar {fy_year + 1}", "cumulative_pct": 100, "amount": float(advance_tax_needed * Decimal("0.25"))},
    ]

    today = date.today()
    for inst in installments:
        month_day = inst["due_date"].split()
        due = date(int(month_day[2]), {"Jun": 6, "Sep": 9, "Dec": 12, "Mar": 3}[month_day[1]], 15)
        inst["overdue"] = today > due

    return ToolResult(
        data={
            "advance_tax_total": float(advance_tax_needed),
            "estimated_liability": float(liability),
            "tds_expected": float(tds),
            "installments": installments,
            "financial_year": financial_year,
        },
        summary=(
            f"Advance tax needed: Rs.{advance_tax_needed:,.0f}. "
            f"Quarterly installments: "
            + ", ".join(
                f"{i['due_date']} Rs.{i['amount']:,.0f}"
                + (" [OVERDUE]" if i["overdue"] else "")
                for i in installments
            )
        ),
    )
