from django.contrib import admin

from .models import Investment


@admin.register(Investment)
class InvestmentAdmin(admin.ModelAdmin):
    list_display = ("user", "financial_year", "section", "instrument", "amount", "institution")
    list_filter = ("financial_year", "section")
    search_fields = ("institution", "user__email")
    ordering = ("-financial_year", "section")
