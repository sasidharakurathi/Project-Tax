from django.contrib import admin

from apps.banking.models import (
    BankAccount,
    BankTransaction,
    CategorizationRule,
    TransactionCategory,
)


@admin.register(TransactionCategory)
class TransactionCategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "category_type", "is_system")
    list_filter = ("category_type", "is_system")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(CategorizationRule)
class CategorizationRuleAdmin(admin.ModelAdmin):
    list_display = ("pattern", "category", "priority", "is_active", "match_count")
    list_filter = ("is_active", "category__category_type")
    search_fields = ("pattern", "notes")
    ordering = ("-priority",)


@admin.register(BankAccount)
class BankAccountAdmin(admin.ModelAdmin):
    list_display = ("bank_name", "account_number_last4", "account_type", "user")
    list_filter = ("account_type", "bank_name")
    search_fields = ("bank_name", "user__email")


@admin.register(BankTransaction)
class BankTransactionAdmin(admin.ModelAdmin):
    list_display = (
        "transaction_date", "description_short", "debit", "credit",
        "category", "financial_year", "account",
    )
    list_filter = ("financial_year", "category__category_type", "is_categorized_manually")
    search_fields = ("description", "utr_ref", "merchant")
    list_select_related = ("category", "account")
    date_hierarchy = "transaction_date"

    @admin.display(description="Description")
    def description_short(self, obj: BankTransaction) -> str:
        return obj.description[:60]
