"""Tests for the investments bounded context (Phase 2)."""
from __future__ import annotations

from decimal import Decimal

import pytest

from apps.accounts.models import User


@pytest.fixture
def user(db):
    return User.objects.create_user(
        username="invtest", email="inv@test.com", password="x"
    )


@pytest.mark.django_db
class TestInvestment:
    def test_create_and_str(self, user):
        from apps.investments.models import Investment

        inv = Investment.objects.create(
            user=user,
            financial_year="2025-26",
            section="80C",
            instrument="elss",
            amount=Decimal("50000"),
            institution="HDFC Mutual Fund",
        )
        assert inv.pk is not None
        assert "80C" in str(inv)
        assert "ELSS" in str(inv).upper() or "elss" in str(inv).lower()

    def test_multiple_sections_same_fy(self, user):
        from apps.investments.models import Investment

        Investment.objects.create(
            user=user, financial_year="2025-26", section="80C",
            instrument="ppf", amount=Decimal("70000"),
        )
        Investment.objects.create(
            user=user, financial_year="2025-26", section="80D",
            instrument="health_insurance", amount=Decimal("25000"),
        )
        Investment.objects.create(
            user=user, financial_year="2025-26", section="80CCD1B",
            instrument="nps_additional", amount=Decimal("50000"),
        )
        assert Investment.objects.filter(user=user, financial_year="2025-26").count() == 3

    def test_section_totals_aggregate_correctly(self, user):
        from django.db.models import Sum
        from apps.investments.models import Investment

        Investment.objects.create(
            user=user, financial_year="2025-26", section="80C",
            instrument="elss", amount=Decimal("50000"),
        )
        Investment.objects.create(
            user=user, financial_year="2025-26", section="80C",
            instrument="ppf", amount=Decimal("70000"),
        )
        Investment.objects.create(
            user=user, financial_year="2025-26", section="80D",
            instrument="health_insurance", amount=Decimal("20000"),
        )

        totals = (
            Investment.objects.filter(user=user, financial_year="2025-26")
            .values("section")
            .annotate(total=Sum("amount"))
        )
        totals_dict = {row["section"]: row["total"] for row in totals}

        assert totals_dict["80C"] == Decimal("120000")
        assert totals_dict["80D"] == Decimal("20000")
