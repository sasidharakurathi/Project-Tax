from __future__ import annotations

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from apps.dashboard.services import DashboardService


def home(request: HttpRequest) -> HttpResponse:
    """Financial-Year Overview dashboard."""
    overview = DashboardService().build_overview(
        request.user if request.user.is_authenticated else None
    )
    return render(request, "dashboard/home.html", {"overview": overview})
