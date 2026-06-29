from django.urls import path

from . import views

app_name = "income"

urlpatterns = [
    path("", views.income_overview, name="overview"),
    path("salary/add/", views.salary_add, name="salary_add"),
    path("salary/<uuid:pk>/delete/", views.salary_delete, name="salary_delete"),
    path("freelance/add/", views.freelance_add, name="freelance_add"),
    path("freelance/<uuid:pk>/delete/", views.freelance_delete, name="freelance_delete"),
]
