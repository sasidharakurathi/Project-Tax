"""
Management command: index_tax_docs

Indexes all documents in data/tax_docs/ into ChromaDB.
Run this after dropping PDF/text files into any subfolder.

Usage:
    python manage.py index_tax_docs
    python manage.py index_tax_docs --subfolder reference
"""
from __future__ import annotations

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Index tax law documents into the ChromaDB vector store for RAG."

    def add_arguments(self, parser):
        parser.add_argument(
            "--subfolder",
            type=str,
            default="",
            help="Only index a specific subfolder (reference, acts, circulars, itr_guides, forms).",
        )

    def handle(self, *args, **options):
        from apps.aiassistant.rag.indexer import index_all_tax_docs, index_text_file, index_pdf_file
        from apps.aiassistant.rag.store import document_count
        from django.conf import settings
        from pathlib import Path

        subfolder = options["subfolder"]
        self.stdout.write("Starting tax document indexing...")

        if subfolder:
            folder = Path(settings.TAX_DOCS_DIR) / subfolder
            if not folder.exists():
                self.stderr.write(f"Subfolder not found: {folder}")
                return
            count = 0
            for txt in folder.glob("*.txt"):
                count += index_text_file(txt, doc_type=subfolder)
            for pdf in folder.glob("*.pdf"):
                count += index_pdf_file(pdf, doc_type=subfolder)
            self.stdout.write(f"Indexed {count} chunks from {subfolder}/")
        else:
            counts = index_all_tax_docs()
            total = sum(counts.values())
            for folder_name, n in counts.items():
                self.stdout.write(f"  {folder_name}: {n} chunks")
            self.stdout.write(f"Total indexed: {total} chunks")

        self.stdout.write(f"Vector store now contains {document_count()} total chunks.")
        self.stdout.write("Done. Run this command again whenever you add new documents.")
