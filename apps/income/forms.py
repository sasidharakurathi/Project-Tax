from django import forms

from .models import FreelanceIncome, SalaryRecord

FY_CHOICES = [("2025-26", "FY 2025-26"), ("2024-25", "FY 2024-25")]

_I = (
    "w-full rounded-lg border border-slate-300 px-3 py-2 text-sm "
    "dark:border-slate-600 dark:bg-slate-800 dark:text-slate-200 "
    "focus:outline-none focus:ring-2 focus:ring-indigo-500"
)


class SalaryRecordForm(forms.ModelForm):
    financial_year = forms.ChoiceField(
        choices=FY_CHOICES,
        widget=forms.Select(attrs={"class": _I}),
    )

    class Meta:
        model = SalaryRecord
        exclude = ("user",)
        widgets = {
            "employer_name": forms.TextInput(attrs={"class": _I, "placeholder": "e.g. Acme Technologies Pvt Ltd"}),
            "employer_pan": forms.TextInput(attrs={"class": _I, "placeholder": "AAACA1234B (optional)"}),
            "gross_salary": forms.NumberInput(attrs={"class": _I, "step": "0.01", "min": "0"}),
            "hra_received": forms.NumberInput(attrs={"class": _I, "step": "0.01", "min": "0"}),
            "other_allowances": forms.NumberInput(attrs={"class": _I, "step": "0.01", "min": "0"}),
            "professional_tax": forms.NumberInput(attrs={"class": _I, "step": "0.01", "min": "0"}),
            "tds_deducted": forms.NumberInput(attrs={"class": _I, "step": "0.01", "min": "0"}),
            "notes": forms.TextInput(attrs={"class": _I, "placeholder": "Optional notes"}),
        }


class FreelanceIncomeForm(forms.ModelForm):
    financial_year = forms.ChoiceField(
        choices=FY_CHOICES,
        widget=forms.Select(attrs={"class": _I}),
    )

    class Meta:
        model = FreelanceIncome
        exclude = ("user",)
        widgets = {
            "client_name": forms.TextInput(attrs={"class": _I, "placeholder": "Client or company name"}),
            "client_pan": forms.TextInput(attrs={"class": _I, "placeholder": "AAACA1234B (optional)"}),
            "invoice_date": forms.DateInput(attrs={"class": _I, "type": "date"}),
            "description": forms.TextInput(attrs={"class": _I, "placeholder": "Brief description of work"}),
            "amount": forms.NumberInput(attrs={"class": _I, "step": "0.01", "min": "0"}),
            "tds_deducted": forms.NumberInput(attrs={"class": _I, "step": "0.01", "min": "0"}),
            "invoice_number": forms.TextInput(attrs={"class": _I, "placeholder": "INV-001 (optional)"}),
        }
