"""
Shared PDF text-extraction helper with password support.

If a PDF is encrypted and no password is supplied, raises
``PdfPasswordRequired`` so the task can set the document to NEEDS_PASSWORD
status rather than FAILED.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


class PdfPasswordRequired(Exception):
    """Raised when a PDF is encrypted and no (or wrong) password was given."""


def extract_pdf_text(doc, password: str = "") -> str:
    """
    Extract all text from a PDF file field.

    Parameters
    ----------
    doc:
        A ``Document`` model instance whose ``.file`` is a PDF.
    password:
        Optional decryption password.

    Raises
    ------
    PdfPasswordRequired
        If the PDF is encrypted and the supplied password is wrong or absent.
    """
    try:
        from pypdf import PdfReader
        from pypdf.errors import FileNotDecryptedError, PdfReadError, WrongPasswordError
    except ImportError as exc:
        raise RuntimeError("pypdf is not installed") from exc

    doc.file.open("rb")
    try:
        try:
            reader = PdfReader(doc.file, password=password or None)
        except WrongPasswordError as exc:
            # pypdf raises this at construction time for a wrong password,
            # before reaching the is_encrypted/decrypt() check below.
            raise PdfPasswordRequired(
                "Incorrect password — the PDF could not be decrypted."
            ) from exc

        if reader.is_encrypted:
            # pypdf sets is_encrypted=True even after a successful decrypt call
            # when auto-decrypt via empty string succeeded. If decrypt() returns
            # 0 the password is wrong; > 0 means it worked.
            if not password:
                raise PdfPasswordRequired(
                    "This PDF is password-protected. Please provide the password to continue."
                )
            result = reader.decrypt(password)
            if result == 0:
                raise PdfPasswordRequired("Incorrect password — the PDF could not be decrypted.")

        pages_text = []
        for page in reader.pages:
            try:
                pages_text.append(page.extract_text() or "")
            except Exception as exc:
                logger.warning("PDF page extraction error: %s", exc)
                pages_text.append("")

        return "\n".join(pages_text)

    except PdfPasswordRequired:
        raise
    except Exception as exc:
        # pypdf raises FileNotDecryptedError / PdfReadError for encrypted PDFs
        # even before we call decrypt(), depending on version.
        err_str = str(exc).lower()
        if "encrypt" in err_str or "password" in err_str or "decrypt" in err_str:
            raise PdfPasswordRequired(
                "This PDF is password-protected. Please provide the password."
            ) from exc
        raise
    finally:
        doc.file.close()
