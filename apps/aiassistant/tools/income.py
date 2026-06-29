"""Income tools — salary, freelance, and banking income data."""
from __future__ import annotations

from decimal import Decimal

from apps.aiassistant.tools.base import ToolResult
from apps.aiassistant.tools.registry import tool

_ZERO = Decimal("0")


@tool(
    name="get_salary_summary",
    description=(
        "Get the user's salary income summary for a financial year. "
        "Returns total gross salary, TDS deducted, HRA received, professional tax, "
        "and per-employer breakdown."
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
def get_salary_summary(user, financial_year: str) -> ToolResult:
    from django.db.models import Sum
    from apps.income.models import SalaryRecord

    records = list(SalaryRecord.objects.filter(user=user, financial_year=financial_year))
    if not records:
        return ToolResult(
            data={"employers": [], "total_gross": 0, "total_tds": 0},
            summary=f"No salary records found for FY {financial_year}. "
                    f"Add them at /income/salary/add/",
        )

    agg = SalaryRecord.objects.filter(user=user, financial_year=financial_year).aggregate(
        gross=Sum("gross_salary"), tds=Sum("tds_deducted"),
        hra=Sum("hra_received"), prof=Sum("professional_tax"),
    )
    employers = [
        {
            "name": r.employer_name,
            "pan": r.employer_pan or "—",
            "gross": float(r.gross_salary),
            "tds": float(r.tds_deducted),
            "hra": float(r.hra_received),
        }
        for r in records
    ]
    return ToolResult(
        data={
            "employers": employers,
            "total_gross": float(agg["gross"] or _ZERO),
            "total_tds": float(agg["tds"] or _ZERO),
            "total_hra": float(agg["hra"] or _ZERO),
            "total_professional_tax": float(agg["prof"] or _ZERO),
            "employer_count": len(records),
        },
        summary=(
            f"Salary from {len(records)} employer(s) in FY {financial_year}: "
            f"Rs.{agg['gross']:,.0f} gross, Rs.{agg['tds']:,.0f} TDS deducted."
        ),
    )


@tool(
    name="get_freelance_summary",
    description=(
        "Get the user's freelance/consulting income for a financial year. "
        "Returns total invoiced amount, TDS deducted, and per-client breakdown."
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
def get_freelance_summary(user, financial_year: str) -> ToolResult:
    from django.db.models import Sum
    from apps.income.models import FreelanceIncome

    records = list(FreelanceIncome.objects.filter(user=user, financial_year=financial_year))
    if not records:
        return ToolResult(
            data={"invoices": [], "total_amount": 0, "total_tds": 0},
            summary=f"No freelance income records for FY {financial_year}.",
        )

    agg = FreelanceIncome.objects.filter(user=user, financial_year=financial_year).aggregate(
        amount=Sum("amount"), tds=Sum("tds_deducted"),
    )
    invoices = [
        {
            "client": r.client_name,
            "date": str(r.invoice_date),
            "amount": float(r.amount),
            "tds": float(r.tds_deducted),
            "description": r.description[:80],
        }
        for r in records
    ]
    return ToolResult(
        data={
            "invoices": invoices,
            "total_amount": float(agg["amount"] or _ZERO),
            "total_tds": float(agg["tds"] or _ZERO),
            "invoice_count": len(records),
        },
        summary=(
            f"{len(records)} freelance invoice(s) in FY {financial_year}: "
            f"Rs.{agg['amount']:,.0f} total, Rs.{agg['tds']:,.0f} TDS deducted."
        ),
    )


@tool(
    name="get_total_income_summary",
    description=(
        "Get the complete income picture for a financial year: salary, freelance, "
        "and bank-statement-derived other income. Shows total TDS from all sources."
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
def get_total_income_summary(user, financial_year: str) -> ToolResult:
    from apps.dashboard.services import DashboardService
    from datetime import date

    svc = DashboardService()
    # Use a date in the middle of the FY to get correct FY calculation
    fy_start_year = int(financial_year[:4])
    overview = svc.build_overview(user, today=date(fy_start_year, 10, 1))

    return ToolResult(
        data={
            "salary_income": float(overview.salary_income),
            "freelance_income": float(overview.freelance_income),
            "other_income": float(overview.other_income),
            "total_income": float(overview.total_income),
            "total_expenses": float(overview.total_expenses),
            "net_savings": float(overview.net_savings),
            "total_tds_deducted": float(overview.total_tds_deducted),
            "estimated_tax": float(overview.estimated_tax_liability),
            "recommended_regime": overview.recommended_regime,
            "financial_year": overview.financial_year,
        },
        summary=(
            f"FY {financial_year} summary: "
            f"Total income Rs.{overview.total_income:,.0f} "
            f"(salary Rs.{overview.salary_income:,.0f}, "
            f"freelance Rs.{overview.freelance_income:,.0f}, "
            f"other Rs.{overview.other_income:,.0f}). "
            f"TDS deducted: Rs.{overview.total_tds_deducted:,.0f}. "
            f"Estimated tax: Rs.{overview.estimated_tax_liability:,.0f} "
            f"({overview.recommended_regime} regime recommended)."
        ),
    )
