from __future__ import annotations

from django import forms

from apps.documents.models import Document, DocumentType

ALLOWED_EXTENSIONS = {".pdf", ".csv", ".xlsx", ".xls"}
MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MB

# Each doc type is parsed by a specific pipeline (spreadsheet vs PDF text
# extraction) — a mismatched extension fails deep inside the Celery task
# with a confusing error after retries, so we catch it here instead.
EXTENSIONS_BY_DOC_TYPE = {
    DocumentType.BANK_STATEMENT: {".csv", ".xlsx", ".xls"},
    DocumentType.FORM16: {".pdf"},
    DocumentType.FORM26AS: {".pdf"},
    DocumentType.AIS: {".pdf"},
    DocumentType.TIS: {".pdf"},
}


_FIELD_CLASSES = (
    "w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm "
    "text-slate-800 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-200"
)


class DocumentUploadForm(forms.Form):
    """Single-file upload with type and optional FY annotation."""

    file = forms.FileField(
        label="File",
        help_text="PDF, CSV, or Excel — max 20 MB",
        widget=forms.ClearableFileInput(attrs={"class": _FIELD_CLASSES}),
    )
    doc_type = forms.ChoiceField(
        choices=DocumentType.choices,
        initial=DocumentType.BANK_STATEMENT,
        label="Document type",
        widget=forms.Select(attrs={"class": _FIELD_CLASSES}),
    )
    financial_year = forms.CharField(
        max_length=9,
        required=False,
        initial="2025-26",
        label="Financial Year",
        help_text="e.g. 2025-26",
        widget=forms.TextInput(attrs={"placeholder": "2025-26", "class": _FIELD_CLASSES}),
    )

    def clean_file(self) -> object:
        f = self.cleaned_data["file"]
        import os
        ext = os.path.splitext(f.name)[1].lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise forms.ValidationError(
                f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
            )
        if f.size > MAX_UPLOAD_BYTES:
            raise forms.ValidationError(
                f"File too large ({f.size / 1024 / 1024:.1f} MB). Maximum is 20 MB."
            )
        return f

    def clean_financial_year(self) -> str:
        fy = self.cleaned_data.get("financial_year", "").strip()
        if fy and not _valid_fy(fy):
            raise forms.ValidationError(
                "Enter a valid financial year in the format YYYY-YY (e.g. 2025-26)."
            )
        return fy

    def clean(self) -> dict:
        cleaned = super().clean()
        f = cleaned.get("file")
        doc_type = cleaned.get("doc_type")
        allowed = EXTENSIONS_BY_DOC_TYPE.get(doc_type)
        if f and allowed:
            import os

            ext = os.path.splitext(f.name)[1].lower()
            if ext not in allowed:
                label = dict(DocumentType.choices).get(doc_type, doc_type)
                raise forms.ValidationError(
                    f"'{label}' expects a {', '.join(sorted(allowed))} file, "
                    f"but you uploaded a '{ext}' file."
                )
        return cleaned


def _valid_fy(fy: str) -> bool:
    import re
    if not re.fullmatch(r"\d{4}-\d{2}", fy):
        return False
    start = int(fy[:4])
    end = int(fy[5:])
    return end == (start + 1) % 100
