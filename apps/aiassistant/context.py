"""
Page context builder.

When the user sends a message, the widget includes the current URL.
This module maps URLs to a plain-English context string injected into
the system prompt so the AI knows what the user is looking at.
"""
from __future__ import annotations

from apps.dashboard.services import current_financial_year


_URL_CONTEXTS = {
    "/": "the main Dashboard (financial year overview)",
    "/income/": "the Income page (salary records and freelance invoices)",
    "/investments/": "the Investments & Deductions page (80C/80D/NPS tracking)",
    "/expenses/": "the Expenses page (manual expense entries)",
    "/banking/transactions/": "the Transactions page (imported bank statement entries)",
    "/documents/": "the Documents page (uploaded Form 16, AIS, bank statements)",
    "/documents/upload/": "the Document Upload page",
    "/tax/calculator/": "the Tax Calculator page (what-if income estimation)",
    "/ai/settings/": "the AI Settings page (API key configuration)",
    "/admin/": "the Admin panel",
}


def build(current_url: str, financial_year: str | None = None) -> str:
    """
    Returns a context string describing the current page and FY.
    """
    fy = financial_year or current_financial_year()[0]

    page_desc = None
    for prefix, desc in _URL_CONTEXTS.items():
        if current_url.startswith(prefix) and prefix != "/":
            page_desc = desc
            break
    if page_desc is None and current_url == "/":
        page_desc = _URL_CONTEXTS["/"]
    if page_desc is None:
        page_desc = f"the page at {current_url}"

    return f"The user is currently on {page_desc}. Active financial year: FY {fy}."
