from __future__ import annotations

import uuid
from pathlib import Path

import pymupdf
from docx import Document as DocxDocument

from rag.models import Document, Page


class DocumentLoader:
    """
    Loads supported document formats into our internal Document model.
    """

    SUPPORTED_EXTENSIONS = {
        ".pdf",
        ".docx",
        ".txt",
        ".md",
    }

    def load(self, path: Path) -> Document:
        """
        Load a document based on its extension.
        """
        path = Path(path)

        if not path.exists():
            raise FileNotFoundError(f"File not found: {path}")

        suffix = path.suffix.lower()

        if suffix not in self.SUPPORTED_EXTENSIONS:
            raise ValueError(f"Unsupported file type: {suffix}")

        if suffix == ".pdf":
            return self._load_pdf(path)

        if suffix == ".docx":
            return self._load_docx(path)

        if suffix in {".txt", ".md"}:
            return self._load_text(path)

        raise RuntimeError("Unexpected loader path.")

    # Private methods for a unified interface
    # --------------------------------------------------
    def _load_pdf(self, path: Path) -> Document:
        pages = []
        metadata = {}

        with pymupdf.open(path) as pdf:
            for i in range(len(pdf)):
                page = pdf[i]
                text_content = str(page.get_text("text"))
                pages.append(Page(number=i + 1, text=text_content))
                # use Page.number & Page.get_text("text") to get data

            if pdf.metadata:
                metadata = dict(pdf.metadata)

            metadata["page_count"] = len(pdf)
            metadata["file_size"] = path.stat().st_size

        return Document(
            id=str(uuid.uuid4()),
            path=path,
            filename=path.name,
            pages=pages,
            metadata=metadata,
        )

    def _load_docx(self, path: Path) -> Document:
        # FIX 2: Convert Path object to a string wrapper: str(path)
        # python-docx strictly expects a string file path or a byte stream.
        doc = DocxDocument(str(path))

        # Extract structural text from paragraphs
        paragraphs_text = [p.text for p in doc.paragraphs if p.text.strip()]

        # Extract text trapped inside docx tables so RAG context isn't lost
        table_text = []
        for table in doc.tables:
            for row in table.rows:
                row_text = [
                    cell.text.strip() for cell in row.cells if cell.text.strip()
                ]
                if row_text:
                    cleaned_row = []
                    for item in row_text:
                        if not cleaned_row or item != cleaned_row[-1]:
                            cleaned_row.append(item)
                    table_text.append(" | ".join(cleaned_row))

        # Combine text elements safely
        combined_text = "\n".join(paragraphs_text + table_text)

        metadata = {
            "page_count": 1,
            "file_size": path.stat().st_size,
        }

        return Document(
            id=str(uuid.uuid4()),
            path=path,
            filename=path.name,
            pages=[
                Page(
                    number=1,
                    text=combined_text,
                )
            ],
            metadata=metadata,
        )

    def _load_text(self, path: Path) -> Document:
        text = path.read_text(
            encoding="utf-8",
            errors="ignore",
        )

        metadata = {
            "page_count": 1,
            "file_size": path.stat().st_size,
        }

        return Document(
            id=str(uuid.uuid4()),
            path=path,
            filename=path.name,
            pages=[
                Page(
                    number=1,
                    text=text,
                )
            ],
            metadata=metadata,
        )
