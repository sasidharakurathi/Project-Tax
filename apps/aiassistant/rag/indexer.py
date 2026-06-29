"""
Document indexer — chunks and indexes tax law documents into ChromaDB.

Supports:
- .txt files (tax reference data we wrote)
- .pdf files (downloaded acts, circulars, ITR guides)
- User-uploaded documents (Form 16, AIS, bank statements already in media/)

Chunking strategy: 1000 characters with 150-character overlap, split on
paragraph boundaries where possible to keep semantic units intact.
"""
from __future__ import annotations

import hashlib
import logging
import re
from pathlib import Path

from django.conf import settings

from apps.aiassistant.rag import store

logger = logging.getLogger(__name__)

_CHUNK_SIZE = 1000
_CHUNK_OVERLAP = 150


def _chunk_text(text: str, source: str) -> list[tuple[str, dict]]:
    """Split text into overlapping chunks. Returns list of (chunk_text, metadata)."""
    text = re.sub(r"\n{3,}", "\n\n", text.strip())
    paragraphs = text.split("\n\n")

    chunks: list[tuple[str, dict]] = []
    current = ""
    chunk_idx = 0

    for para in paragraphs:
        para = para.strip()
        if not para:
            continue

        if len(current) + len(para) > _CHUNK_SIZE and current:
            chunks.append((current.strip(), {"source": source, "chunk": chunk_idx}))
            # Overlap: keep last _CHUNK_OVERLAP chars of current chunk
            current = current[-_CHUNK_OVERLAP:] + "\n\n" + para
            chunk_idx += 1
        else:
            current = (current + "\n\n" + para).strip() if current else para

    if current.strip():
        chunks.append((current.strip(), {"source": source, "chunk": chunk_idx}))

    return chunks


def _doc_id(source: str, chunk_idx: int) -> str:
    h = hashlib.md5(f"{source}:{chunk_idx}".encode()).hexdigest()[:8]
    return f"{Path(source).stem}_{chunk_idx}_{h}"


def index_text_file(path: Path, doc_type: str = "reference") -> int:
    """Index a .txt file. Returns number of chunks indexed."""
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except Exception as exc:
        logger.warning("Cannot read %s: %s", path, exc)
        return 0

    chunks = _chunk_text(text, source=str(path.name))
    count = 0
    for chunk_text, meta in chunks:
        meta["doc_type"] = doc_type
        meta["filename"] = path.name
        doc_id = _doc_id(path.name, meta["chunk"])
        if store.add_document(doc_id, chunk_text, meta):
            count += 1
    return count


def index_pdf_file(path: Path, doc_type: str = "act") -> int:
    """Extract text from PDF and index it. Returns number of chunks indexed."""
    try:
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        pages_text = []
        for page in reader.pages:
            t = page.extract_text()
            if t:
                pages_text.append(t)
        full_text = "\n\n".join(pages_text)
    except Exception as exc:
        logger.warning("Cannot parse PDF %s: %s", path, exc)
        return 0

    chunks = _chunk_text(full_text, source=str(path.name))
    count = 0
    for chunk_text, meta in chunks:
        meta["doc_type"] = doc_type
        meta["filename"] = path.name
        doc_id = _doc_id(path.name, meta["chunk"])
        if store.add_document(doc_id, chunk_text, meta):
            count += 1
    return count


def index_all_tax_docs() -> dict[str, int]:
    """
    Index all documents in data/tax_docs/.
    Returns counts per subfolder.
    """
    base = Path(settings.TAX_DOCS_DIR)
    if not base.exists():
        logger.warning("TAX_DOCS_DIR %s does not exist", base)
        return {}

    counts: dict[str, int] = {}

    subfolder_types = {
        "reference": "reference",
        "acts": "act",
        "circulars": "circular",
        "itr_guides": "itr_guide",
        "forms": "form",
    }

    for subfolder, doc_type in subfolder_types.items():
        folder = base / subfolder
        if not folder.exists():
            continue
        count = 0
        for txt_file in folder.glob("*.txt"):
            count += index_text_file(txt_file, doc_type=doc_type)
        for pdf_file in folder.glob("*.pdf"):
            count += index_pdf_file(pdf_file, doc_type=doc_type)
        counts[subfolder] = count
        logger.info("Indexed %d chunks from %s/", count, subfolder)

    return counts


def index_user_document(document_id: int) -> int:
    """
    Index a user-uploaded document (Form 16, AIS, bank statement).
    The document must have status=DONE and be a PDF/text file.
    """
    try:
        from apps.documents.models import Document, DocumentStatus
        doc = Document.objects.get(pk=document_id, status=DocumentStatus.DONE)
        path = Path(doc.file.path)

        if path.suffix.lower() == ".pdf":
            return index_pdf_file(path, doc_type=f"user_{doc.doc_type}")
        elif path.suffix.lower() in (".txt", ".csv"):
            return index_text_file(path, doc_type=f"user_{doc.doc_type}")
        return 0
    except Exception as exc:
        logger.warning("Cannot index user document %s: %s", document_id, exc)
        return 0
