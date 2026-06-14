from django.contrib import admin

from apps.taxengine.models import (
    DeductionLimit,
    FinancialYear,
    SurchargeBand,
    TaxCalculation,
    TaxParameter,
    TaxSlab,
)


class TaxSlabInline(admin.TabularInline):
    model = TaxSlab
    extra = 0


class TaxParameterInline(admin.TabularInline):
    model = TaxParameter
    extra = 0


@admin.register(FinancialYear)
class FinancialYearAdmin(admin.ModelAdmin):
    list_display = ("label", "assessment_year", "starts_on", "ends_on", "is_active")
    inlines = [TaxParameterInline]


@admin.register(TaxSlab)
class TaxSlabAdmin(admin.ModelAdmin):
    list_display = (
        "financial_year", "regime", "category",
        "lower_bound", "upper_bound", "rate_percent",
    )
    list_filter = ("financial_year", "regime", "category")
    list_editable = ("rate_percent",)


@admin.register(SurchargeBand)
class SurchargeBandAdmin(admin.ModelAdmin):
    list_display = ("financial_year", "regime", "income_threshold", "rate_percent")
    list_filter = ("financial_year", "regime")


@admin.register(TaxParameter)
class TaxParameterAdmin(admin.ModelAdmin):
    list_display = ("financial_year", "key", "regime", "value", "law_section")
    list_filter = ("financial_year", "regime", "key")
    list_editable = ("value",)
    search_fields = ("key", "law_section")


@admin.register(DeductionLimit)
class DeductionLimitAdmin(admin.ModelAdmin):
    list_display = (
        "financial_year", "section", "label",
        "max_amount", "allowed_in_new_regime",
    )
    list_filter = ("financial_year", "allowed_in_new_regime")
    list_editable = ("max_amount", "allowed_in_new_regime")


@admin.register(TaxCalculation)
class TaxCalculationAdmin(admin.ModelAdmin):
    list_display = (
        "user", "financial_year", "regime",
        "taxable_income", "total_tax", "created_at",
    )
    list_filter = ("financial_year", "regime")
    readonly_fields = ("result",)
