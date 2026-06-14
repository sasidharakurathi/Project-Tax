from django.urls import path

from apps.taxengine import views

app_name = "taxengine"

urlpatterns = [
    path("calculator/", views.calculator_page, name="calculator"),
    path("calculate/", views.calculate, name="calculate"),
]
