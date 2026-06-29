from __future__ import annotations

from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.dashboard.services import current_financial_year
from apps.expenses.forms import ExpenseForm
from apps.expenses.models import Expense

ZERO = Decimal("0")


def _default_fy() -> str:
    fy, _ = current_financial_year()
    return fy


@login_required
def expenses_list(request: HttpRequest) -> HttpResponse:
    default_fy = _default_fy()
    fy = request.GET.get("fy", default_fy)

    expenses = Expense.objects.filter(user=request.user, financial_year=fy).order_by("-date")

    agg = expenses.aggregate(total=Sum("amount"))
    business_total = (
        expenses.filter(is_business_expense=True).aggregate(t=Sum("amount"))["t"] or ZERO
    )

    fy_set = set(
        Expense.objects.filter(user=request.user).values_list("financial_year", flat=True)
    )
    fy_set.add(default_fy)
    financial_years = sorted(fy_set, reverse=True)

    return render(request, "expenses/list.html", {
        "expenses": expenses,
        "active_fy": fy,
        "financial_years": financial_years,
        "total_expenses": agg["total"] or ZERO,
        "business_total": business_total,
    })


@login_required
def expense_add(request: HttpRequest) -> HttpResponse:
    if request.method == "POST":
        form = ExpenseForm(request.POST)
        if form.is_valid():
            record = form.save(commit=False)
            record.user = request.user
            record.save()
            return redirect(f"/expenses/?fy={record.financial_year}")
    else:
        form = ExpenseForm(initial={"financial_year": request.GET.get("fy", _default_fy())})
    return render(request, "expenses/add.html", {"form": form})


@login_required
@require_POST
def expense_delete(request: HttpRequest, pk: int) -> HttpResponse:
    record = get_object_or_404(Expense, pk=pk, user=request.user)
    fy = record.financial_year
    record.delete()
    return redirect(f"/expenses/?fy={fy}")
