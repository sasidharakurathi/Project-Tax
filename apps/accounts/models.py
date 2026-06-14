"""
User and TaxProfile models.

We use a custom ``User`` from day one (Django best practice — swapping later is
painful) with email as the primary identifier. ``TaxProfile`` holds the
India-specific taxpayer attributes that drive the tax engine.
"""
from __future__ import annotations

from django.contrib.auth.models import AbstractUser
from django.db import models

from apps.core.models import TimeStampedModel


class User(AbstractUser):
    """Custom user keyed by email."""

    email = models.EmailField("email address", unique=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["username"]

    def __str__(self) -> str:
        return self.email or self.username


class TaxpayerType(models.TextChoices):
    INDIVIDUAL = "individual", "Individual (salaried)"
    FREELANCER = "freelancer", "Freelancer / Consultant"
    PROFESSIONAL = "professional", "Professional (44ADA eligible)"
    BUSINESS = "business", "Business"
    MIXED = "mixed", "Mixed income"


class ResidentialStatus(models.TextChoices):
    RESIDENT = "resident", "Resident"
    RNOR = "rnor", "Resident but Not Ordinarily Resident"
    NON_RESIDENT = "nri", "Non-Resident"


class TaxProfile(TimeStampedModel):
    """
    India-specific taxpayer profile. One per user.

    PAN is stored encrypted at rest (see ``apps.core.fields`` once wired) — for
    now we keep the raw column but mask it in the admin/UI; the encryption layer
    is a follow-up task tracked in the roadmap.
    """

    user = models.OneToOneField(
        "accounts.User", on_delete=models.CASCADE, related_name="tax_profile"
    )
    full_name = models.CharField(max_length=150, blank=True)
    pan = models.CharField("PAN", max_length=10, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    taxpayer_type = models.CharField(
        max_length=20,
        choices=TaxpayerType.choices,
        default=TaxpayerType.INDIVIDUAL,
    )
    residential_status = models.CharField(
        max_length=20,
        choices=ResidentialStatus.choices,
        default=ResidentialStatus.RESIDENT,
    )
    # Senior-citizen status affects slabs/limits; derived from DOB when present.
    is_senior_citizen = models.BooleanField(default=False)
    is_super_senior_citizen = models.BooleanField(default=False)

    has_gst_registration = models.BooleanField(default=False)
    gstin = models.CharField("GSTIN", max_length=15, blank=True)

    # Whether the user has opted out of the (default) new regime.
    opted_out_of_new_regime = models.BooleanField(default=False)

    class Meta:
        verbose_name = "Tax profile"

    def __str__(self) -> str:
        return f"TaxProfile<{self.user.email}>"

    @property
    def masked_pan(self) -> str:
        if not self.pan or len(self.pan) < 4:
            return "—"
        return f"{self.pan[:2]}XXXXX{self.pan[-1]}"
