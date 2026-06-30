"""Transaction and spending tools — filtered bank transactions and breakdowns."""
from __future__ import annotations

from apps.aiassistant.tools.base import ToolResult
from apps.aiassistant.tools.registry import tool


@tool(
    name="get_transactions",
    description=(
        "Get bank transactions filtered by financial year, category, keyword, or date range. "
        "Use this to answer questions like 'show my food expenses' or 'find UPI payments in June'."
    ),
    parameters={
        "type": "object",
        "properties": {
            "financial_year": {
                "type": "string",
                "description": "Financial year in format YYYY-YY, e.g. 2025-26",
            },
            "category_slug": {
                "type": "string",
                "description": "Category slug to filter by, e.g. salary, food-dining, upi-transfer",
            },
            "keyword": {
                "type": "string",
                "description": "Keyword to search in transaction narration",
            },
            "limit": {
                "type": "integer",
                "description": "Max number of transactions to return (default 20, max 50)",
            },
        },
        "required": ["financial_year"],
    },
)
def get_transactions(
    user,
    financial_year: str,
    category_slug: str = "",
    keyword: str = "",
    limit: int = 20,
) -> ToolResult:
    from django.db.models import Sum, Q
    from apps.banking.models import BankTransaction

    limit = min(max(1, limit), 50)
    qs = BankTransaction.objects.filter(
        account__user=user,
        financial_year=financial_year,
    ).select_related("category")

    if category_slug:
        qs = qs.filter(category__slug=category_slug)
    if keyword:
        qs = qs.filter(description__icontains=keyword)

    total_credit = qs.aggregate(s=Sum("credit"))["s"] or 0
    total_debit = qs.aggregate(s=Sum("debit"))["s"] or 0
    count = qs.count()

    txns = [
        {
            "date": str(t.transaction_date),
            "narration": t.description[:80],
            "credit": float(t.credit),
            "debit": float(t.debit),
            "category": t.category.name if t.category else "Uncategorized",
        }
        for t in qs.order_by("-transaction_date")[:limit]
    ]

    filters_desc = []
    if category_slug:
        filters_desc.append(f"category={category_slug}")
    if keyword:
        filters_desc.append(f"keyword='{keyword}'")

    return ToolResult(
        data={
            "transactions": txns,
            "total_count": count,
            "shown": len(txns),
            "total_credit": float(total_credit),
            "total_debit": float(total_debit),
            "financial_year": financial_year,
        },
        summary=(
            f"Found {count} transaction(s)"
            + (f" [{', '.join(filters_desc)}]" if filters_desc else "")
            + f" in FY {financial_year}. "
            f"Total credits: Rs.{total_credit:,.0f}, debits: Rs.{total_debit:,.0f}. "
            f"Showing {len(txns)}."
        ),
    )


@tool(
    name="get_spending_breakdown",
    description=(
        "Get a breakdown of spending by category for a financial year. "
        "Shows top expense categories, total spent, and percentage of income. "
        "Use this for 'where am I spending most' questions."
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
def get_spending_breakdown(user, financial_year: str) -> ToolResult:
    from django.db.models import Sum
    from apps.banking.models import BankTransaction

    rows = (
        BankTransaction.objects.filter(
            account__user=user,
            financial_year=financial_year,
            category__category_type="expense",
        )
        .values("category__name", "category__slug")
        .annotate(total=Sum("debit"))
        .order_by("-total")
    )

    categories = [
        {
            "category": r["category__name"] or "Uncategorized",
            "slug": r["category__slug"] or "",
            "total": float(r["total"] or 0),
        }
        for r in rows
    ]
    grand_total = sum(c["total"] for c in categories)

    for c in categories:
        c["pct"] = round(c["total"] / grand_total * 100, 1) if grand_total else 0

    return ToolResult(
        data={
            "categories": categories,
            "grand_total": grand_total,
            "financial_year": financial_year,
        },
        summary=(
            f"Total expenses FY {financial_year}: Rs.{grand_total:,.0f} across "
            f"{len(categories)} categories. "
            + (
                f"Top: {categories[0]['category']} Rs.{categories[0]['total']:,.0f} "
                f"({categories[0]['pct']}%)"
                if categories else ""
            )
        ),
    )
