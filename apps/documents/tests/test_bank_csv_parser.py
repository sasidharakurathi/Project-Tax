"""
Tests for the bank-statement CSV/XLSX parser.

Covers bank profile auto-detection, comma-formatted amounts, the generic
fallback path, and rows that should be skipped (blank/zero-amount).
"""
from __future__ import annotations

import io
from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock

import msoffcrypto
import openpyxl
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from msoffcrypto.exceptions import InvalidKeyError

from apps.documents.models import Document, DocumentType
from apps.documents.parsers._pdf_utils import PdfPasswordRequired
from apps.documents.parsers.bank_csv import (
    _OLE_SIGNATURE,
    _decrypt_office_bytes,
    parse_bank_statement,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def user(django_user_model):
    return django_user_model.objects.create_user(
        username="parser-tester", email="parser-tester@example.com", password="pass12345"
    )


def _doc(user, content: str, filename="statement.csv") -> Document:
    doc = Document.objects.create(
        user=user,
        original_filename=filename,
        doc_type=DocumentType.BANK_STATEMENT,
        financial_year="2025-26",
    )
    doc.file.save(filename, SimpleUploadedFile(filename, content.encode("utf-8")))
    return doc


def _xlsx_doc(user, rows: list[tuple], filename="statement.xlsx") -> Document:
    wb = openpyxl.Workbook()
    ws = wb.active
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)

    doc = Document.objects.create(
        user=user,
        original_filename=filename,
        doc_type=DocumentType.BANK_STATEMENT,
        financial_year="2025-26",
    )
    doc.file.save(filename, SimpleUploadedFile(filename, buf.getvalue()))
    return doc


def test_generic_csv_with_comma_amounts(user):
    content = (
        "Date,Description,Debit,Credit,Balance\n"
        "01/04/2025,SALARY CREDIT ACME CORP,,85000.00,85000.00\n"
        "03/04/2025,SWIGGY ORDER,450.00,,84550.00\n"
        "05/04/2025,LARGE TRANSFER,,\"1,23,456.78\",\"2,08,006.78\"\n"
    )
    doc = _doc(user, content)

    result = parse_bank_statement(doc)

    assert result.success
    assert len(result.transactions) == 3
    salary = next(t for t in result.transactions if "SALARY" in t.description)
    assert salary.transaction_date == date(2025, 4, 1)
    assert salary.credit == Decimal("85000.00")

    large = next(t for t in result.transactions if "LARGE TRANSFER" in t.description)
    assert large.credit == Decimal("123456.78")


def test_extra_unquoted_commas_in_a_row_do_not_crash_parser(user):
    """Malformed rows (e.g. an unquoted comma-grouped number) should be
    skipped gracefully rather than raising, since real-world exports are
    not always well-formed CSV."""
    content = (
        "Date,Description,Debit,Credit,Balance\n"
        "01/04/2025,SALARY CREDIT ACME CORP,,85000.00,85000.00\n"
        "05/04/2025,BAD ROW,,1234.56,2,08,006.78\n"
    )
    doc = _doc(user, content, filename="malformed.csv")

    result = parse_bank_statement(doc)

    assert result.success
    assert any("SALARY" in t.description for t in result.transactions)


def test_hdfc_profile_detected_via_narration_column(user):
    content = (
        "Date,Narration,Value Dat,Debit Amount,Credit Amount,Chq/Ref Number,Closing Balance\n"
        "01/04/25,SALARY CREDIT,01/04/25,,85000.00,REF123,85000.00\n"
    )
    doc = _doc(user, content)

    result = parse_bank_statement(doc)

    assert result.success
    assert len(result.transactions) == 1
    txn = result.transactions[0]
    assert txn.description == "SALARY CREDIT"
    assert txn.credit == Decimal("85000.00")
    assert txn.utr_ref == "REF123"


def test_zero_amount_rows_are_skipped(user):
    content = (
        "Date,Description,Debit,Credit,Balance\n"
        "01/04/2025,OPENING BALANCE,0,0,1000.00\n"
        "02/04/2025,REAL TXN,100.00,,900.00\n"
    )
    doc = _doc(user, content)

    result = parse_bank_statement(doc)

    assert result.success
    assert len(result.transactions) == 1
    assert result.transactions[0].description == "REAL TXN"


def test_no_header_row_returns_failure(user):
    doc = _doc(user, "this is not a bank statement at all\njust some text\n")

    result = parse_bank_statement(doc)

    assert result.success is False
    assert result.errors


def test_xlsx_with_metadata_rows_and_details_column(user):
    """Regression test for a real SBI Excel export: 2-cell metadata rows
    containing keyword "date"/"balance" used to be mistaken for the header
    (since the old threshold only required 2 non-empty cells), and the
    "Details" description column wasn't recognised by the generic profile,
    so every transaction row got silently skipped."""
    rows = [
        ("Mr. EXAMPLE NAME", "State Bank of India"),
        ("Date of Statement  :  16-06-2026", "Branch Code  :  20343"),
        ("Clear Balance  :  1,817.80CR", "Branch Phone   :  9247501765"),
        ("Limit  :  0.00", "Account Number  :  41922726676"),
        ("Date", "Details", "Ref No/Cheque No", "Debit", "Credit", "Balance"),
        ("01/04/2025", "WDL TFR UPI/DR/123 SOMEONE", "", 20.00, "", 191.49),
        ("02/04/2025", "DEP TFR UPI/CR/456 SOMEONE ELSE", "", "", 300.00, 491.49),
    ]
    doc = _xlsx_doc(user, rows)

    result = parse_bank_statement(doc)

    assert result.success
    assert len(result.transactions) == 2
    assert result.bank_name == "SBI"
    # The labelled "Account Number" (...6676) must win over the unlabelled
    # branch-phone digit group (...1765) that appears earlier in the file.
    assert result.account_number_last4 == "6676"
    txn = result.transactions[0]
    assert txn.description == "WDL TFR UPI/DR/123 SOMEONE"
    assert txn.debit == Decimal("20.00")


# ----- encrypted .xlsx handling --------------------------------------------
# msoffcrypto-tool can only decrypt, not encrypt, so we can't generate a real
# password-protected fixture file in-process. These tests mock OfficeFile to
# exercise the three branches of _decrypt_office_bytes() directly.


def test_decrypt_office_bytes_no_password_raises_needs_password(monkeypatch):
    fake_file = MagicMock()
    fake_file.is_encrypted.return_value = True
    monkeypatch.setattr(msoffcrypto, "OfficeFile", lambda f: fake_file)

    with pytest.raises(PdfPasswordRequired):
        _decrypt_office_bytes(_OLE_SIGNATURE + b"junk", "")


def test_decrypt_office_bytes_wrong_password_raises(monkeypatch):
    fake_file = MagicMock()
    fake_file.is_encrypted.return_value = True
    fake_file.decrypt.side_effect = InvalidKeyError("bad password")
    monkeypatch.setattr(msoffcrypto, "OfficeFile", lambda f: fake_file)

    with pytest.raises(PdfPasswordRequired):
        _decrypt_office_bytes(_OLE_SIGNATURE + b"junk", "wrong-password")
    # load_key must be called without the buggy verify_password=True check —
    # see _decrypt_office_bytes docstring for why.
    fake_file.load_key.assert_called_once_with(password="wrong-password", verify_password=False)


def test_decrypt_office_bytes_correct_password_returns_decrypted_bytes(monkeypatch):
    fake_file = MagicMock()
    fake_file.is_encrypted.return_value = True

    def fake_decrypt(buf):
        buf.write(b"PK\x03\x04decrypted-xlsx-payload")

    fake_file.decrypt.side_effect = fake_decrypt
    monkeypatch.setattr(msoffcrypto, "OfficeFile", lambda f: fake_file)

    out = _decrypt_office_bytes(_OLE_SIGNATURE + b"junk", "correct-password")

    assert out == b"PK\x03\x04decrypted-xlsx-payload"
    fake_file.load_key.assert_called_once_with(password="correct-password", verify_password=False)
