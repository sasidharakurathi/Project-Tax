"""Form 16 PDF parser — text extraction with password support."""
from __future__ import annotations

import logging

from apps.documents.parsers._pdf_utils import PdfPasswordRequired, extract_pdf_text

logger = logging.getLogger(__name__)


def parse_form16(doc, password: str = "") -> dict:
    """Extract raw text from Form 16 PDF; raise PdfPasswordRequired if encrypted."""
    text = extract_pdf_text(doc, password=password)
    return {
        "raw_text": text[:4000],
        "note": (
            "Form 16 text extracted. Structured salary breakup + TDS parsing is in Phase 2."
        ),
    }
