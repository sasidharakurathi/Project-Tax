from django import forms

from .models import Investment

FY_CHOICES = [("2025-26", "FY 2025-26"), ("2024-25", "FY 2024-25")]

_I = (
    "w-full rounded-lg border border-slate-300 px-3 py-2 text-sm "
    "dark:border-slate-600 dark:bg-slate-800 dark:text-slate-200 "
    "focus:outline-none focus:ring-2 focus:ring-indigo-500"
)


class InvestmentForm(forms.ModelForm):
    financial_year = forms.ChoiceField(
        choices=FY_CHOICES,
        widget=forms.Select(attrs={"class": _I}),
    )

    class Meta:
        model = Investment
        exclude = ("user",)
        widgets = {
            "section": forms.Select(attrs={"class": _I}),
            "instrument": forms.Select(attrs={"class": _I}),
            "amount": forms.NumberInput(attrs={"class": _I, "step": "0.01", "min": "0"}),
            "date": forms.DateInput(attrs={"class": _I, "type": "date"}),
            "institution": forms.TextInput(attrs={"class": _I, "placeholder": "SBI, HDFC, LIC, etc. (optional)"}),
            "reference": forms.TextInput(attrs={"class": _I, "placeholder": "Policy / folio / account no. (optional)"}),
            "notes": forms.TextInput(attrs={"class": _I, "placeholder": "Optional notes"}),
        }
