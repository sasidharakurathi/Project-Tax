"""Root URL configuration for TaxPilot AI."""
from __future__ import annotations

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("apps.dashboard.urls")),
    path("tax/", include("apps.taxengine.urls")),
    path("documents/", include("apps.documents.urls")),
    path("banking/", include("apps.banking.urls")),
    path("income/", include("apps.income.urls")),
    path("investments/", include("apps.investments.urls")),
    path("expenses/", include("apps.expenses.urls")),
    path("ai/", include("apps.aiassistant.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
