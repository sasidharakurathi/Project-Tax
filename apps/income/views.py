from __future__ import annotations

import uuid
from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.db import IntegrityError
from django.db.models import Sum
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.dashboard.services import current_financial_year
from apps.income.forms import FreelanceIncomeForm, SalaryRecordForm
from apps.income.models import FreelanceIncome, SalaryRecord

ZERO = Decimal("0")


def _default_fy() -> str:
    fy, _ = current_financial_year()
    return fy


@login_required
def income_overview(request: HttpRequest) -> HttpResponse:
    default_fy = _default_fy()
    fy = request.GET.get("fy", default_fy)

    salary_qs = SalaryRecord.objects.filter(user=request.user, financial_year=fy)
    freelance_qs = FreelanceIncome.objects.filter(user=request.user, financial_year=fy)

    s_agg = salary_qs.aggregate(gross=Sum("gross_salary"), tds=Sum("tds_deducted"))
    f_agg = freelance_qs.aggregate(amount=Sum("amount"), tds=Sum("tds_deducted"))

    salary_total = s_agg["gross"] or ZERO
    freelance_total = f_agg["amount"] or ZERO
    total_tds = (s_agg["tds"] or ZERO) + (f_agg["tds"] or ZERO)

    # Build FY list from all records; always include current FY.
    fy_set = set(
        list(SalaryRecord.objects.filter(user=request.user).values_list("financial_year", flat=True))
        + list(FreelanceIncome.objects.filter(user=request.user).values_list("financial_year", flat=True))
    )
    fy_set.add(default_fy)
    financial_years = sorted(fy_set, reverse=True)

    return render(request, "income/overview.html", {
        "salary_records": salary_qs,
        "freelance_records": freelance_qs,
        "active_fy": fy,
        "financial_years": financial_years,
        "salary_total": salary_total,
        "freelance_total": freelance_total,
        "total_gross": salary_total + freelance_total,
        "total_tds": total_tds,
    })


@login_required
def salary_add(request: HttpRequest) -> HttpResponse:
    if request.method == "POST":
        form = SalaryRecordForm(request.POST)
        if form.is_valid():
            record = form.save(commit=False)
            record.user = request.user
            try:
                record.save()
            except IntegrityError:
                form.add_error(
                    "employer_name",
                    "A salary record for this employer and financial year already exists.",
                )
            else:
                return redirect(f"/income/?fy={record.financial_year}")
    else:
        form = SalaryRecordForm(initial={"financial_year": request.GET.get("fy", _default_fy())})
    return render(request, "income/salary_form.html", {"form": form})


@login_required
@require_POST
def salary_delete(request: HttpRequest, pk: uuid.UUID) -> HttpResponse:
    record = get_object_or_404(SalaryRecord, pk=pk, user=request.user)
    fy = record.financial_year
    record.delete()
    return redirect(f"/income/?fy={fy}")


@login_required
def freelance_add(request: HttpRequest) -> HttpResponse:
    if request.method == "POST":
        form = FreelanceIncomeForm(request.POST)
        if form.is_valid():
            record = form.save(commit=False)
            record.user = request.user
            record.save()
            return redirect(f"/income/?fy={record.financial_year}")
    else:
        form = FreelanceIncomeForm(initial={"financial_year": request.GET.get("fy", _default_fy())})
    return render(request, "income/freelance_form.html", {"form": form})


@login_required
@require_POST
def freelance_delete(request: HttpRequest, pk: uuid.UUID) -> HttpResponse:
    record = get_object_or_404(FreelanceIncome, pk=pk, user=request.user)
    fy = record.financial_year
    record.delete()
    return redirect(f"/income/?fy={fy}")
