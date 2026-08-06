from __future__ import annotations

import hashlib
import pickle

from rag.config import CACHE_DIR
from rag.models import EmbeddedChunk


class EmbeddingCache:
    CACHE_FILE = CACHE_DIR / "embeddings.pkl"

    def __init__(self):
        CACHE_DIR.mkdir(parents=True, exist_ok=True)

        if self.CACHE_FILE.exists():
            with open(self.CACHE_FILE, "rb") as f:
                self.cache = pickle.load(f)
        else:
            self.cache = {}

    def _hash(self, text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def load(
        self,
        document_text: str,
    ) -> list[EmbeddedChunk] | None:
        key = self._hash(document_text)
        return self.cache.get(key)

    def save(
        self,
        document_text: str,
        embedded_chunks: list[EmbeddedChunk],
    ) -> None:
        key = self._hash(document_text)

        self.cache[key] = embedded_chunks

        with open(self.CACHE_FILE, "wb") as f:
            pickle.dump(self.cache, f)
