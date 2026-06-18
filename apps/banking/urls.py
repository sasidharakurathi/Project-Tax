from django.urls import path

from apps.banking import views

app_name = "banking"

urlpatterns = [
    path("transactions/", views.transaction_list, name="transaction_list"),
    path("transactions/<uuid:pk>/categorize/", views.transaction_categorize, name="categorize"),
]
