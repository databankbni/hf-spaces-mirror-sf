from __future__ import annotations

from pathlib import Path

import chromadb
from chromadb.utils import embedding_functions

from app.config import DATA_DIR

CHROMA_DIR = DATA_DIR / "chroma"
KNOWLEDGE_DIR = DATA_DIR / "knowledge"
COLLECTION_NAME = "aryvv_knowledge"


class RAGService:
    def __init__(self) -> None:
        self._collection = None
        self._ready = False
        self._initialized = False

    def _ensure_init(self) -> None:
        if self._initialized:
            return
        self._initialized = True
        if not CHROMA_DIR.exists():
            return
        try:
            client = chromadb.PersistentClient(path=str(CHROMA_DIR))
            ef = embedding_functions.SentenceTransformerEmbeddingFunction(
                model_name="all-MiniLM-L6-v2"
            )
            self._collection = client.get_or_create_collection(
                name=COLLECTION_NAME,
                embedding_function=ef,
            )
            self._ready = self._collection.count() > 0
        except BaseException:
            self._ready = False

    @property
    def is_ready(self) -> bool:
        self._ensure_init()
        return self._ready and self._collection is not None

    def retrieve(self, query: str, top_k: int = 4) -> list[str]:
        fallback = self._fallback_read(query, top_k)
        try:
            self._ensure_init()
            if self.is_ready and self._collection is not None:
                results = self._collection.query(query_texts=[query], n_results=top_k)
                docs = results.get("documents", [[]])[0]
                if docs:
                    return [d for d in docs if d]
        except BaseException:
            pass
        return fallback

    def _fallback_read(self, query: str, top_k: int) -> list[str]:
        """Simple keyword fallback when Chroma index is not built."""
        q = query.lower()
        chunks: list[tuple[int, str]] = []
        if not KNOWLEDGE_DIR.exists():
            return []

        for path in KNOWLEDGE_DIR.rglob("*.md"):
            text = path.read_text(encoding="utf-8")
            score = sum(1 for word in q.split() if len(word) > 3 and word in text.lower())
            if score > 0:
                chunks.append((score, text[:1500]))

        chunks.sort(key=lambda x: x[0], reverse=True)
        return [c for _, c in chunks[:top_k]]


rag_service = RAGService()
