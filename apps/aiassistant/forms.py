from __future__ import annotations

from django import forms

from apps.aiassistant.models import APICredential, AIProvider


class APICredentialForm(forms.ModelForm):
    api_key = forms.CharField(
        label="API Key",
        widget=forms.PasswordInput(
            attrs={
                "class": "w-full rounded-lg border border-slate-300 px-3 py-2 text-sm "
                         "font-mono dark:border-slate-600 dark:bg-slate-800",
                "placeholder": "Paste your API key here",
                "autocomplete": "off",
            }
        ),
        required=False,
        help_text="Leave blank to keep the existing key.",
    )
    provider = forms.ChoiceField(
        choices=AIProvider.choices,
        widget=forms.Select(
            attrs={
                "class": "rounded-lg border border-slate-300 px-3 py-2 text-sm "
                         "dark:border-slate-600 dark:bg-slate-800",
            }
        ),
    )
    model_override = forms.CharField(
        label="Model override (optional)",
        required=False,
        widget=forms.TextInput(
            attrs={
                "class": "w-full rounded-lg border border-slate-300 px-3 py-2 text-sm "
                         "font-mono dark:border-slate-600 dark:bg-slate-800",
                "placeholder": "e.g. gemma-4-31b-it (leave blank for auto-selection)",
            }
        ),
    )

    class Meta:
        model = APICredential
        fields = ["provider", "model_override"]

    def save_with_user(self, user) -> APICredential:
        cred, _ = APICredential.objects.get_or_create(user=user)
        cred.provider = self.cleaned_data["provider"]
        cred.model_override = self.cleaned_data.get("model_override", "")

        raw_key = self.cleaned_data.get("api_key", "").strip()
        if raw_key:
            cred.set_api_key(raw_key)
            cred.validated_ok = False  # re-validate on next use
            cred.last_validated_at = None

        cred.is_active = True
        cred.save()
        return cred
