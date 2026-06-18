"""Form 26AS / AIS / TIS PDF parser — text extraction with password support."""
from __future__ import annotations

import logging
import re

from apps.documents.parsers._pdf_utils import PdfPasswordRequired, extract_pdf_text

logger = logging.getLogger(__name__)


def parse_26as(doc, password: str = "") -> dict:
    """Extract text and attempt best-effort TDS amount scan."""
    text = extract_pdf_text(doc, password=password)
    result: dict = {"raw_text": text[:6000], "tds_entries": [], "advance_tax": []}

    for m in re.finditer(r"TDS.*?(\d[\d,]+\.\d{2})", text, re.IGNORECASE):
        result["tds_entries"].append({"amount_raw": m.group(1)})

    result["note"] = (
        "26AS/AIS text extracted. Structured TDS + advance-tax parsing is in Phase 2."
    )
    return result
