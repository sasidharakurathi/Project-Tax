from django import forms

from .models import Expense

FY_CHOICES = [("2025-26", "FY 2025-26"), ("2024-25", "FY 2024-25")]

_I = (
    "w-full rounded-lg border border-slate-300 px-3 py-2 text-sm "
    "dark:border-slate-600 dark:bg-slate-800 dark:text-slate-200 "
    "focus:outline-none focus:ring-2 focus:ring-indigo-500"
)


class ExpenseForm(forms.ModelForm):
    financial_year = forms.ChoiceField(
        choices=FY_CHOICES,
        widget=forms.Select(attrs={"class": _I}),
    )

    class Meta:
        model = Expense
        exclude = ("user",)
        widgets = {
            "date": forms.DateInput(attrs={"class": _I, "type": "date"}),
            "description": forms.TextInput(attrs={"class": _I, "placeholder": "What was this expense for?"}),
            "amount": forms.NumberInput(attrs={"class": _I, "step": "0.01", "min": "0"}),
            "category": forms.Select(attrs={"class": _I}),
            "is_business_expense": forms.CheckboxInput(
                attrs={"class": "h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"}
            ),
            "notes": forms.TextInput(attrs={"class": _I, "placeholder": "Optional notes"}),
        }
