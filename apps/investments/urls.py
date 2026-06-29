from django.urls import path

from . import views

app_name = "investments"

urlpatterns = [
    path("", views.investments_overview, name="overview"),
    path("add/", views.investment_add, name="add"),
    path("<uuid:pk>/delete/", views.investment_delete, name="delete"),
]
