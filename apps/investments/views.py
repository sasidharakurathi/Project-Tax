from __future__ import annotations

import uuid
from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.dashboard.services import current_financial_year
from apps.investments.forms import InvestmentForm
from apps.investments.models import Investment, InvestmentSection
from apps.taxengine.repositories import TaxRuleRepository

ZERO = Decimal("0")


def _default_fy() -> str:
    fy, _ = current_financial_year()
    return fy


@login_required
def investments_overview(request: HttpRequest) -> HttpResponse:
    default_fy = _default_fy()
    fy = request.GET.get("fy", default_fy)

    investments = list(
        Investment.objects.filter(user=request.user, financial_year=fy)
        .order_by("section", "instrument")
    )

    # Section totals from DB.
    totals_qs = (
        Investment.objects.filter(user=request.user, financial_year=fy)
        .values("section")
        .annotate(total=Sum("amount"))
    )
    section_totals: dict[str, Decimal] = {row["section"]: row["total"] or ZERO for row in totals_qs}

    # Deduction limits from the DB-driven tax engine.
    repo = TaxRuleRepository()
    fy_obj = repo.get_financial_year(fy)
    db_limits = repo.deduction_limits(fy_obj) if fy_obj else {}

    section_summary = []
    for section_val, section_label in InvestmentSection.choices:
        total = section_totals.get(section_val, ZERO)
        limit_obj = db_limits.get(section_val)
        limit = limit_obj.max_amount if limit_obj else None
        if limit and limit > 0:
            pct = min(int(total / limit * 100), 100)
        else:
            pct = 0
        section_summary.append({
            "section": section_val,
            "label": section_label,
            "total": total,
            "limit": limit,
            "pct": pct,
            "items": [inv for inv in investments if inv.section == section_val],
        })

    total_invested = sum(section_totals.values(), ZERO)

    fy_set = set(
        Investment.objects.filter(user=request.user)
        .values_list("financial_year", flat=True)
    )
    fy_set.add(default_fy)
    financial_years = sorted(fy_set, reverse=True)

    return render(request, "investments/overview.html", {
        "section_summary": section_summary,
        "active_fy": fy,
        "financial_years": financial_years,
        "total_invested": total_invested,
    })


@login_required
def investment_add(request: HttpRequest) -> HttpResponse:
    if request.method == "POST":
        form = InvestmentForm(request.POST)
        if form.is_valid():
            record = form.save(commit=False)
            record.user = request.user
            record.save()
            return redirect(f"/investments/?fy={record.financial_year}")
    else:
        form = InvestmentForm(initial={"financial_year": request.GET.get("fy", _default_fy())})
    return render(request, "investments/add.html", {"form": form})


@login_required
@require_POST
def investment_delete(request: HttpRequest, pk: uuid.UUID) -> HttpResponse:
    record = get_object_or_404(Investment, pk=pk, user=request.user)
    fy = record.financial_year
    record.delete()
    return redirect(f"/investments/?fy={fy}")
