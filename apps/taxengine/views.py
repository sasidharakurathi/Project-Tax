"""
Tax calculator / regime comparison views.

The form posts to an HTMX endpoint that returns the explainable breakdown
partial, so the result updates in place — the basis of the What-If Simulator.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from apps.taxengine.dto import TaxComputationInput
from apps.taxengine.services.calculator import (
    TaxCalculatorService,
    UnknownFinancialYear,
)


def _decimal(request: HttpRequest, field: str, default: str = "0") -> Decimal:
    raw = (request.POST.get(field) or request.GET.get(field) or default).replace(",", "").strip()
    try:
        return Decimal(raw or default)
    except (InvalidOperation, ValueError):
        return Decimal(default)


def calculator_page(request: HttpRequest) -> HttpResponse:
    """Render the full calculator page (shell + initial empty result)."""
    return render(
        request,
        "taxengine/calculator.html",
        {"financial_year": request.GET.get("fy", "2025-26")},
    )


def calculate(request: HttpRequest) -> HttpResponse:
    """HTMX endpoint: compute both regimes and return the result partial."""
    fy = request.POST.get("financial_year", "2025-26")
    deductions = {
        "80C": _decimal(request, "ded_80c"),
        "80D": _decimal(request, "ded_80d"),
        "80CCD1B": _decimal(request, "ded_80ccd1b"),
        "24B": _decimal(request, "ded_24b"),
    }
    data = TaxComputationInput(
        financial_year=fy,
        regime="new",  # overridden by compare_regimes
        category=request.POST.get("category", "general"),
        gross_salary=_decimal(request, "gross_salary"),
        has_salary_income=_decimal(request, "gross_salary") > 0,
        professional_gross_receipts=_decimal(request, "professional_receipts"),
        use_presumptive_44ada=request.POST.get("use_44ada") == "on",
        other_income=_decimal(request, "other_income"),
        deductions={k: v for k, v in deductions.items() if v > 0},
        employer_nps_80ccd2=_decimal(request, "employer_nps"),
    )

    service = TaxCalculatorService()
    try:
        comparison = service.compare_regimes(data)
    except UnknownFinancialYear as exc:
        # htmx only swaps 2xx/3xx responses by default — this is a normal
        # user-facing message (unknown FY), not a failed request.
        return render(request, "taxengine/_error.html", {"message": str(exc)})

    return render(
        request,
        "taxengine/_result.html",
        {"comparison": comparison, "fy": fy},
    )
