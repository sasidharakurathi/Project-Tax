from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from apps.accounts.models import TaxProfile, User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = ("email", "username", "is_staff", "is_active")
    ordering = ("email",)
    search_fields = ("email", "username")


@admin.register(TaxProfile)
class TaxProfileAdmin(admin.ModelAdmin):
    list_display = (
        "user", "taxpayer_type", "residential_status",
        "masked_pan", "has_gst_registration",
    )
    list_filter = ("taxpayer_type", "residential_status", "has_gst_registration")
    search_fields = ("user__email", "full_name", "pan", "gstin")
