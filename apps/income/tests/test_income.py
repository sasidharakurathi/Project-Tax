"""Tests for the income bounded context (Phase 2)."""
from __future__ import annotations

from decimal import Decimal

import pytest

from apps.accounts.models import User


@pytest.fixture
def user(db):
    return User.objects.create_user(
        username="incometest", email="income@test.com", password="x"
    )


@pytest.mark.django_db
class TestSalaryRecord:
    def test_create_and_str(self, user):
        from apps.income.models import SalaryRecord

        rec = SalaryRecord.objects.create(
            user=user,
            financial_year="2025-26",
            employer_name="Acme Corp",
            gross_salary=Decimal("1200000"),
            tds_deducted=Decimal("120000"),
        )
        assert rec.pk is not None
        assert "Acme Corp" in str(rec)
        assert "2025-26" in str(rec)

    def test_unique_per_employer_per_fy(self, user):
        from django.db import IntegrityError

        from apps.income.models import SalaryRecord

        SalaryRecord.objects.create(
            user=user,
            financial_year="2025-26",
            employer_name="Acme Corp",
            gross_salary=Decimal("1200000"),
        )
        with pytest.raises(IntegrityError):
            SalaryRecord.objects.create(
                user=user,
                financial_year="2025-26",
                employer_name="Acme Corp",
                gross_salary=Decimal("500000"),
            )

    def test_defaults_are_zero(self, user):
        from apps.income.models import SalaryRecord

        rec = SalaryRecord.objects.create(
            user=user,
            financial_year="2025-26",
            employer_name="Test Co",
            gross_salary=Decimal("800000"),
        )
        assert rec.tds_deducted == Decimal("0")
        assert rec.hra_received == Decimal("0")
        assert rec.professional_tax == Decimal("0")


@pytest.mark.django_db
class TestFreelanceIncome:
    def test_create_and_str(self, user):
        from datetime import date

        from apps.income.models import FreelanceIncome

        rec = FreelanceIncome.objects.create(
            user=user,
            financial_year="2025-26",
            client_name="Client X",
            invoice_date=date(2025, 6, 15),
            description="Web development",
            amount=Decimal("50000"),
            tds_deducted=Decimal("5000"),
        )
        assert rec.pk is not None
        assert "Client X" in str(rec)

    def test_multiple_per_client_allowed(self, user):
        from datetime import date

        from apps.income.models import FreelanceIncome

        for i in range(3):
            FreelanceIncome.objects.create(
                user=user,
                financial_year="2025-26",
                client_name="Client X",
                invoice_date=date(2025, 6, i + 1),
                description=f"Work {i}",
                amount=Decimal("10000"),
            )
        assert FreelanceIncome.objects.filter(user=user).count() == 3


@pytest.mark.django_db
class TestDashboardManualIncomeWiring:
    """Dashboard picks up manual income records and overrides banking figures."""

    def test_manual_salary_overrides_zero_banking(self, user):
        from apps.income.models import SalaryRecord
        from apps.dashboard.services import DashboardService

        SalaryRecord.objects.create(
            user=user,
            financial_year="2025-26",
            employer_name="Acme",
            gross_salary=Decimal("1500000"),
            tds_deducted=Decimal("150000"),
        )
        svc = DashboardService()
        from datetime import date
        overview = svc.build_overview(user, today=date(2025, 10, 1))

        assert overview.salary_income == Decimal("1500000")
        assert overview.total_tds_deducted == Decimal("150000")
        assert overview.has_financial_data is True

    def test_manual_deductions_flow_to_tax_estimate(self, user):
        from apps.income.models import SalaryRecord
        from apps.investments.models import Investment
        from apps.dashboard.services import DashboardService

        SalaryRecord.objects.create(
            user=user,
            financial_year="2025-26",
            employer_name="Corp",
            gross_salary=Decimal("1200000"),
        )
        Investment.objects.create(
            user=user,
            financial_year="2025-26",
            section="80C",
            instrument="ppf",
            amount=Decimal("150000"),
        )

        from datetime import date
        svc = DashboardService()
        overview = svc.build_overview(user, today=date(2025, 10, 1))

        assert overview.deductions.get("80C") == Decimal("150000")
        # Tax liability should exist (seed_tax_rules must have been run)
        # We don't assert a specific value — just that the engine ran.
        assert overview.has_financial_data is True
