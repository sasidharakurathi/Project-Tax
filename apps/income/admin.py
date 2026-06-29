from django.contrib import admin

from .models import FreelanceIncome, SalaryRecord


@admin.register(SalaryRecord)
class SalaryRecordAdmin(admin.ModelAdmin):
    list_display = ("user", "financial_year", "employer_name", "gross_salary", "tds_deducted")
    list_filter = ("financial_year",)
    search_fields = ("employer_name", "user__email")
    ordering = ("-financial_year", "employer_name")


@admin.register(FreelanceIncome)
class FreelanceIncomeAdmin(admin.ModelAdmin):
    list_display = ("user", "financial_year", "client_name", "amount", "tds_deducted", "invoice_date")
    list_filter = ("financial_year",)
    search_fields = ("client_name", "user__email")
    ordering = ("-invoice_date",)
