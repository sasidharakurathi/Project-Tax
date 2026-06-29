from django.contrib import admin

from .models import Expense


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ("user", "financial_year", "date", "description", "amount", "category", "is_business_expense")
    list_filter = ("financial_year", "category", "is_business_expense")
    search_fields = ("description", "user__email")
    ordering = ("-date",)
