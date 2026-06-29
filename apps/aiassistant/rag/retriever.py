"""
RAG retriever — builds context for the AI from relevant indexed documents.
"""
from __future__ import annotations

from apps.aiassistant.rag import store

_DEFAULT_N = 4
_MAX_CONTEXT_CHARS = 3000


def retrieve(query: str, n_results: int = _DEFAULT_N, doc_type: str | None = None) -> str:
    """
    Retrieve relevant tax law chunks for a query.
    Returns a formatted context string ready to inject into the system prompt.
    """
    where = {"doc_type": doc_type} if doc_type else None
    chunks = store.search(query, n_results=n_results, where=where)

    if not chunks:
        return ""

    parts = []
    total_chars = 0
    for chunk in chunks:
        text = chunk["text"]
        source = chunk["metadata"].get("filename", "tax_docs")
        snippet = f"[Source: {source}]\n{text}"
        if total_chars + len(snippet) > _MAX_CONTEXT_CHARS:
            break
        parts.append(snippet)
        total_chars += len(snippet)

    if not parts:
        return ""

    return "RELEVANT TAX KNOWLEDGE:\n" + "\n\n---\n\n".join(parts)


def is_available() -> bool:
    """Returns True if the vector store has indexed documents."""
    return store.document_count() > 0
