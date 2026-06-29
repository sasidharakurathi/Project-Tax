"""
ChromaDB vector store wrapper.

Uses ChromaDB's default embedding model (all-MiniLM-L6-v2, runs locally).
This keeps the RAG retrieval completely offline — Gemini API calls are only
used for generation, not embeddings.
"""
from __future__ import annotations

import logging
from pathlib import Path

from django.conf import settings

logger = logging.getLogger(__name__)

_COLLECTION_NAME = "tax_knowledge"
_client = None
_collection = None


def _get_collection():
    global _client, _collection
    if _collection is not None:
        return _collection

    try:
        import chromadb
        vector_dir = Path(settings.VECTOR_STORE_DIR)
        vector_dir.mkdir(parents=True, exist_ok=True)
        _client = chromadb.PersistentClient(path=str(vector_dir))
        _collection = _client.get_or_create_collection(
            name=_COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )
        return _collection
    except Exception as exc:
        logger.warning("ChromaDB initialisation failed: %s", exc)
        return None


def add_document(doc_id: str, text: str, metadata: dict) -> bool:
    """Add or update a document chunk in the vector store."""
    col = _get_collection()
    if col is None:
        return False
    try:
        col.upsert(ids=[doc_id], documents=[text], metadatas=[metadata])
        return True
    except Exception as exc:
        logger.warning("ChromaDB upsert failed for %s: %s", doc_id, exc)
        return False


def search(query: str, n_results: int = 5, where: dict | None = None) -> list[dict]:
    """
    Semantic search over indexed tax documents.
    Returns list of {text, metadata, distance} dicts.
    """
    col = _get_collection()
    if col is None:
        return []
    try:
        kwargs: dict = {"query_texts": [query], "n_results": min(n_results, 10)}
        if where:
            kwargs["where"] = where
        results = col.query(**kwargs)
        chunks = []
        for i, doc in enumerate(results["documents"][0]):
            chunks.append({
                "text": doc,
                "metadata": results["metadatas"][0][i],
                "distance": results["distances"][0][i],
            })
        return chunks
    except Exception as exc:
        logger.warning("ChromaDB search failed: %s", exc)
        return []


def document_count() -> int:
    col = _get_collection()
    return col.count() if col else 0
