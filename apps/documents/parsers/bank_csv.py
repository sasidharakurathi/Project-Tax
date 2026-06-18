"""
Bank statement parser — CSV and Excel formats.

Supports auto-detection of:
  SBI      — "Txn Date,Value Date,Description,Ref No./Cheque No.,Debit,Credit,Balance"
  HDFC     — "Date,Narration,Value Dat,Debit Amount,Credit Amount,Chq/Ref Number,Closing Balance"
  ICICI    — "Transaction Date,Transaction Remarks,Withdrawal Amount (INR),Deposit Amount (INR),Balance (INR)"
  Axis     — "Tran Date,Chq No,Transaction Remarks,Withdrawal Amount (INR),Deposit Amount (INR),Closing Balance (INR)"
  Kotak    — "Transaction Date,Description,Chq/Ref Number,Withdrawal Amount (Dr),Deposit Amount (Cr),Balance"
  Generic  — fallback: detect date/desc/debit/credit/balance columns by keyword

Amount values may contain commas (1,23,456.78) and are normalised before
conversion to Decimal.

Password-protected ``.xlsx``/``.xls`` files (common for bank-issued exports)
are detected by their OLE Compound File signature and decrypted via
msoffcrypto-tool before being handed to openpyxl. If no/wrong password is
supplied, ``PdfPasswordRequired`` is raised (shared with the PDF pipeline)
so the task can set the document to NEEDS_PASSWORD status, same as Form16.
"""
from __future__ import annotations

import csv
import io
import logging
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Iterator

from apps.documents.parsers._pdf_utils import PdfPasswordRequired
from apps.documents.parsers.base import ParseResult, ParsedTransaction

logger = logging.getLogger(__name__)

# OLE Compound File signature — Excel uses this container for password
# encryption even on .xlsx files (the real OOXML zip is the encrypted payload).
_OLE_SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

# ----- column-name aliases for each bank --------------------------------

_BANK_PROFILES: list[dict] = [
    {
        "name": "SBI",
        "detect": lambda hdrs: any("txn date" in h for h in hdrs),
        "date_col": ("txn date",),
        "value_date_col": ("value date",),
        "desc_col": ("description",),
        "ref_col": ("ref no", "cheque no"),
        "debit_col": ("debit",),
        "credit_col": ("credit",),
        "balance_col": ("balance",),
        "date_formats": ("%d %b %Y", "%d/%m/%Y", "%d-%m-%Y"),
    },
    {
        "name": "HDFC",
        "detect": lambda hdrs: any("narration" in h for h in hdrs),
        "date_col": ("date",),
        "value_date_col": ("value dat",),
        "desc_col": ("narration",),
        "ref_col": ("chq/ref number",),
        "debit_col": ("debit amount",),
        "credit_col": ("credit amount",),
        "balance_col": ("closing balance",),
        "date_formats": ("%d/%m/%y", "%d/%m/%Y", "%d-%m-%Y"),
    },
    {
        "name": "ICICI",
        "detect": lambda hdrs: any("transaction remarks" in h for h in hdrs)
            and any("withdrawal amount" in h for h in hdrs),
        "date_col": ("transaction date",),
        "value_date_col": ("value date",),
        "desc_col": ("transaction remarks",),
        "ref_col": ("s no",),
        "debit_col": ("withdrawal amount",),
        "credit_col": ("deposit amount",),
        "balance_col": ("balance",),
        "date_formats": ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d"),
    },
    {
        "name": "Axis",
        "detect": lambda hdrs: any("tran date" in h for h in hdrs),
        "date_col": ("tran date",),
        "value_date_col": ("value date",),
        "desc_col": ("transaction remarks",),
        "ref_col": ("chq no",),
        "debit_col": ("withdrawal amount",),
        "credit_col": ("deposit amount",),
        "balance_col": ("closing balance",),
        "date_formats": ("%d-%m-%Y", "%d/%m/%Y"),
    },
    {
        "name": "Kotak",
        "detect": lambda hdrs: any("withdrawal amount (dr)" in h for h in hdrs),
        "date_col": ("transaction date",),
        "value_date_col": ("value date",),
        "desc_col": ("description",),
        "ref_col": ("chq/ref number",),
        "debit_col": ("withdrawal amount (dr)",),
        "credit_col": ("deposit amount (cr)",),
        "balance_col": ("balance",),
        "date_formats": ("%d-%m-%Y", "%d/%m/%Y"),
    },
]


def parse_bank_statement(doc, password: str = "") -> ParseResult:  # noqa: ANN001
    """Entry point: dispatch to CSV or XLSX parser based on file extension.

    Raises ``PdfPasswordRequired`` if the file is an encrypted workbook and
    no/wrong password was supplied.
    """
    result = ParseResult()
    ext = doc.file_ext

    try:
        doc.file.open("rb")
        raw_bytes = doc.file.read()
        doc.file.close()
    except Exception as exc:
        result.errors.append(f"Could not read file: {exc}")
        return result

    if raw_bytes.startswith(_OLE_SIGNATURE):
        raw_bytes = _decrypt_office_bytes(raw_bytes, password)

    if ext in {".xlsx", ".xls"}:
        return _parse_xlsx(raw_bytes, result)
    else:
        return _parse_csv(raw_bytes, result)


def _decrypt_office_bytes(raw_bytes: bytes, password: str) -> bytes:
    """Decrypt a password-protected Excel file, returning the inner OOXML bytes.

    Note: ``load_key(..., verify_password=True)`` is not used here — for some
    real-world files msoffcrypto's standalone verifier rejects the correct
    password (key-verification hash mismatch) even though ``decrypt()`` with
    that same password succeeds and produces a valid file. ``decrypt()``
    itself reliably raises ``InvalidKeyError`` on a genuinely wrong password,
    so that's the single source of truth here.
    """
    try:
        import msoffcrypto
        from msoffcrypto.exceptions import InvalidKeyError
    except ImportError as exc:
        raise RuntimeError("msoffcrypto-tool is not installed") from exc

    office_file = msoffcrypto.OfficeFile(io.BytesIO(raw_bytes))
    if not office_file.is_encrypted():
        return raw_bytes

    if not password:
        raise PdfPasswordRequired(
            "This Excel file is password-protected. Please provide the password to continue."
        )

    office_file.load_key(password=password, verify_password=False)

    decrypted = io.BytesIO()
    try:
        office_file.decrypt(decrypted)
    except InvalidKeyError as exc:
        raise PdfPasswordRequired(
            "Incorrect password — the Excel file could not be decrypted."
        ) from exc

    return decrypted.getvalue()


# ----- CSV ----------------------------------------------------------------

def _parse_csv(raw_bytes: bytes, result: ParseResult) -> ParseResult:
    text = _decode(raw_bytes)
    lines = text.splitlines()
    header_idx, sep = _find_header(lines)
    if header_idx is None:
        preview = "; ".join(repr(l) for l in lines[:5] if l.strip())
        result.errors.append(
            f"Could not locate a header row. File preview: {preview or '(empty file)'}"
        )
        return result

    reader = csv.DictReader(lines[header_idx:], delimiter=sep)
    rows = list(reader)
    # DictReader may return rows where all values are None/empty if the
    # separator was wrong — filter those out early.
    rows = [r for r in rows if any(v and str(v).strip() for v in r.values())]
    if not rows:
        result.errors.append(
            f"Header found at line {header_idx + 1} (sep={repr(sep)}) but no data rows follow."
        )
        return result

    hdrs_lower = [k.strip().lower() for k in rows[0].keys()]
    profile = _detect_profile(hdrs_lower)

    # Collect metadata (bank name, account number) from pre-header lines.
    for line in lines[:header_idx]:
        _extract_metadata(line, result)

    for row in rows:
        txn = _map_row(row, profile)
        if txn:
            result.transactions.append(txn)

    result.success = bool(result.transactions)
    if not result.transactions:
        result.errors.append(
            "Header columns detected but no valid transactions parsed. "
            "Check that date and amount columns match a supported format. "
            f"Columns found: {', '.join(hdrs_lower[:10])}"
        )
    return result


def _parse_xlsx(raw_bytes: bytes, result: ParseResult) -> ParseResult:
    try:
        import openpyxl
    except ImportError:
        result.errors.append("openpyxl not installed; cannot parse .xlsx files.")
        return result

    wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=True)
    ws = wb.active
    rows_iter = ws.iter_rows(values_only=True)

    all_rows = [row for row in rows_iter if any(c is not None for c in row)]
    header_idx = None
    fallback_idx = None
    for i, row in enumerate(all_rows[:80]):
        non_empty = [str(c).strip() for c in row if c is not None and str(c).strip()]
        # Require >= 3 cells before trusting a keyword match — bank-statement
        # metadata lines (e.g. "Date of Statement : 16-06-2026", 2 cells)
        # otherwise get mistaken for the real header row.
        if len(non_empty) < 3:
            continue
        has_keyword = any(
            any(kw in cell.lower() for kw in _HEADER_KEYWORDS)
            for cell in non_empty
        )
        if has_keyword:
            header_idx = i
            break
        if fallback_idx is None and len(non_empty) >= 4:
            fallback_idx = i

    header_idx = header_idx if header_idx is not None else fallback_idx
    if header_idx is None:
        result.errors.append("Could not locate a header row in Excel file.")
        return result

    headers = [str(c).strip() if c is not None else "" for c in all_rows[header_idx]]
    hdrs_lower = [h.lower() for h in headers]
    profile = _detect_profile(hdrs_lower)

    # Collect metadata (bank name, account number) from pre-header rows.
    for row in all_rows[:header_idx]:
        line = " ".join(str(c) for c in row if c is not None)
        _extract_metadata(line, result)

    for raw_row in all_rows[header_idx + 1:]:
        row_dict = dict(zip(headers, raw_row))
        txn = _map_row(row_dict, profile)
        if txn:
            result.transactions.append(txn)

    result.success = bool(result.transactions)
    if not result.transactions:
        result.errors.append("No valid transactions found in Excel file.")
    return result


# ----- helpers ------------------------------------------------------------

def _decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")


_HEADER_KEYWORDS = {
    "date", "txn", "tran", "narration", "description", "remarks", "particulars",
    "debit", "credit", "withdrawal", "deposit", "amount", "balance", "ref",
    "cheque", "chq", "sl no", "value",
}


def _find_header(lines: list[str]) -> tuple[int | None, str]:
    """
    Scan up to 80 lines for the header row using four strategies:
    1. A row that contains recognised header keywords (most reliable).
    2. Any row with >= 4 tokens on any known separator.
    3. Any row with >= 3 tokens (looser fallback).
    4. First non-blank row (last resort).
    """
    separators = (",", "\t", ";", "|")
    best_keyword: tuple[int, str] | None = None
    best_wide: tuple[int, str] | None = None
    best_narrow: tuple[int, str] | None = None

    for i, line in enumerate(lines[:80]):
        stripped = line.strip()
        if not stripped:
            continue

        for sep in separators:
            parts = [p.strip() for p in stripped.split(sep)]
            n = len(parts)
            if n < 2:
                continue

            # Keyword match is only meaningful when the row has enough columns
            # to plausibly be a header (>= 3), ruling out "Start Date:,value" rows.
            if n >= 3:
                has_keyword = any(
                    any(kw in p.lower() for kw in _HEADER_KEYWORDS)
                    for p in parts
                )
                if has_keyword and best_keyword is None:
                    best_keyword = (i, sep)

            if n >= 4 and best_wide is None:
                best_wide = (i, sep)
            if n >= 3 and best_narrow is None:
                best_narrow = (i, sep)

        # A keyword match with >= 3 cols is the strongest signal.
        if best_keyword:
            return best_keyword

    return best_wide or best_narrow or (None, ",")


def _detect_profile(hdrs_lower: list[str]) -> dict:
    for p in _BANK_PROFILES:
        if p["detect"](hdrs_lower):
            return p
    return _generic_profile(hdrs_lower)


def _generic_profile(hdrs_lower: list[str]) -> dict:
    """Build a profile by keyword-scanning the actual header tokens."""
    def _find(*keywords):
        for kw in keywords:
            for h in hdrs_lower:
                if kw in h:
                    return (h,)
        return ()

    return {
        "name": "Generic",
        "date_col": _find("date", "txn"),
        "value_date_col": _find("value date", "val date"),
        "desc_col": _find("description", "narration", "remarks", "particulars", "details"),
        "ref_col": _find("ref", "cheque", "chq", "utr"),
        "debit_col": _find("debit", "withdrawal", "dr", "amount dr"),
        "credit_col": _find("credit", "deposit", "cr", "amount cr"),
        "balance_col": _find("balance"),
        "date_formats": ("%d/%m/%Y", "%d-%m-%Y", "%d %b %Y", "%Y-%m-%d", "%d/%m/%y"),
    }


def _col(row: dict, aliases: tuple, default: str = "") -> str:
    # csv.DictReader stashes any columns beyond the header count under a
    # ``None`` key (e.g. an unquoted comma-formatted number) — skip those.
    row_lower = {k.strip().lower(): v for k, v in row.items() if k is not None}
    for alias in aliases:
        v = row_lower.get(alias.strip().lower())
        if v is not None:
            return str(v).strip()
    return default


def _parse_amount(raw: str) -> Decimal:
    if not raw or str(raw).strip() in ("", "-", "–", "nil", "none"):
        return Decimal("0")
    cleaned = re.sub(r"[,\s₹]", "", str(raw).strip())
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return Decimal("0")


def _parse_date(raw: str, formats: tuple) -> date | None:
    if not raw or str(raw).strip() in ("", "-"):
        return None
    raw = str(raw).strip()
    for fmt in formats:
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


def _map_row(row: dict, profile: dict) -> ParsedTransaction | None:
    date_formats = profile.get("date_formats", ("%d/%m/%Y", "%d-%m-%Y"))

    raw_date = _col(row, profile.get("date_col", ()))
    txn_date = _parse_date(raw_date, date_formats)
    if txn_date is None:
        return None  # skip header duplicates and blank rows

    raw_val = _col(row, profile.get("value_date_col", ()))
    val_date = _parse_date(raw_val, date_formats)

    desc = _col(row, profile.get("desc_col", ()))
    if not desc:
        return None

    debit = _parse_amount(_col(row, profile.get("debit_col", ())))
    credit = _parse_amount(_col(row, profile.get("credit_col", ())))

    # Some banks use a single Amount + Dr/Cr column.
    if debit == 0 and credit == 0:
        amount_raw = _col(row, ("amount", "amount (inr)"))
        dc_raw = _col(row, ("dr / cr", "dr/cr", "type")).upper()
        amt = _parse_amount(amount_raw)
        if "CR" in dc_raw:
            credit = amt
        elif "DR" in dc_raw:
            debit = amt

    if debit == 0 and credit == 0:
        return None  # skip zero-amount rows

    balance = _parse_amount(_col(row, profile.get("balance_col", ()))) or None
    utr = _col(row, profile.get("ref_col", ()))

    raw_row_clean = {k: str(v) for k, v in row.items() if k is not None and v is not None}
    return ParsedTransaction(
        transaction_date=txn_date,
        value_date=val_date,
        description=desc,
        debit=debit,
        credit=credit,
        balance=balance,
        utr_ref=utr[:50] if utr else "",
        raw_row=raw_row_clean,
    )


_ACCOUNT_LABEL_RE = re.compile(r"account\s*(?:no\.?|number)\s*[:\-]?\s*(\d{6,20})", re.I)


def _extract_metadata(line: str, result: ParseResult) -> None:
    """Pick up account number and bank name from pre-header metadata lines."""
    line_lower = line.lower()
    if "state bank" in line_lower or "sbi" in line_lower:
        result.bank_name = result.bank_name or "SBI"
    elif "hdfc" in line_lower:
        result.bank_name = result.bank_name or "HDFC Bank"
    elif "icici" in line_lower:
        result.bank_name = result.bank_name or "ICICI Bank"
    elif "axis" in line_lower:
        result.bank_name = result.bank_name or "Axis Bank"
    elif "kotak" in line_lower:
        result.bank_name = result.bank_name or "Kotak Bank"

    # An explicitly labelled "Account Number: ..." line is authoritative and
    # overrides any earlier guess — statements also contain other 8-16 digit
    # numbers (branch phone, CIF, MICR) that would otherwise be mistaken for
    # the account number if they appear first.
    labelled = _ACCOUNT_LABEL_RE.search(line)
    if labelled:
        result.account_number_last4 = labelled.group(1)[-4:]
        return

    if not result.account_number_last4:
        m = re.search(r"\b(\d{8,16})\b", line)
        if m:
            result.account_number_last4 = m.group(1)[-4:]
