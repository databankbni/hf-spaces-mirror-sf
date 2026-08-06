from __future__ import annotations

import math
import pickle
import re
from abc import ABC, abstractmethod
from pathlib import Path

import faiss
import numpy as np

from rag.models import (
    Chunk,
    EmbeddedChunk,
    RetrievedChunk,
)


class Retriever(ABC):
    @abstractmethod
    def add_documents(
        self,
        chunks: list[EmbeddedChunk],
    ) -> None: ...

    @abstractmethod
    def search(
        self,
        query: str,
        query_embedding: np.ndarray,
        top_k: int,
    ) -> list[RetrievedChunk]: ...

    @abstractmethod
    def save(
        self,
        path: Path,
    ) -> None: ...

    @abstractmethod
    def load(
        self,
        path: Path,
    ) -> None: ...


class FAISSRetriever(Retriever):
    def __init__(self):
        self.index = None
        self.chunks: list[EmbeddedChunk] = []

    def add_documents(
        self,
        chunks: list[EmbeddedChunk],
    ) -> None:
        if not chunks:
            return

        new_embeddings = np.stack([c.embedding for c in chunks]).astype(np.float32)
        dimension = new_embeddings.shape[1]

        if self.index is None:
            self.index = faiss.IndexFlatIP(dimension)

        self.index.add(new_embeddings)
        self.chunks.extend(chunks)

    def search(
        self,
        query: str,
        query_embedding: np.ndarray,
        top_k: int,
    ) -> list[RetrievedChunk]:
        if self.index is None or self.index.ntotal == 0:
            return []

        # FAISS explicitly operates on the dense query vector embedding
        query_vector = np.expand_dims(query_embedding, axis=0).astype(np.float32)
        scores, indices = self.index.search(query_vector, top_k)

        results = []
        for score, idx in zip(scores[0], indices[0]):
            if idx == -1:
                continue

            results.append(
                RetrievedChunk(
                    chunk=self.chunks[idx].chunk,
                    retrieval_score=float(score),
                    final_score=float(score),
                )
            )
        return results

    def save(
        self,
        path: Path,
    ) -> None:
        path.mkdir(parents=True, exist_ok=True)
        if self.index is not None:
            faiss.write_index(self.index, str(path / "index.faiss"))
        with open(path / "chunks.pkl", "wb") as f:
            pickle.dump(self.chunks, f)

    def load(
        self,
        path: Path,
    ) -> None:
        index_path = path / "index.faiss"
        if index_path.exists():
            self.index = faiss.read_index(str(index_path))
        else:
            self.index = None
        with open(path / "chunks.pkl", "rb") as f:
            self.chunks = pickle.load(f)


class BM25Retriever(Retriever):
    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.chunks: list[EmbeddedChunk] = []
        self.corpus_size = 0
        self.avg_doc_len = 0.0
        self.doc_lengths: list[int] = []
        self.doc_term_freqs: list[dict[str, int]] = []
        self.idf: dict[str, float] = {}

    def _tokenize(self, text: str) -> list[str]:
        return re.findall(r"\w+", text.lower())

    def _get_chunk_text(self, embedded_chunk: EmbeddedChunk) -> str:
        inner_node = getattr(embedded_chunk, "chunk", embedded_chunk)
        return str(getattr(inner_node, "text", getattr(inner_node, "content", "")))

    def add_documents(self, chunks: list[EmbeddedChunk]) -> None:
        if not chunks:
            return

        self.chunks.extend(chunks)
        self.corpus_size = len(self.chunks)

        for chunk in chunks:
            text = self._get_chunk_text(chunk)
            tokens = self._tokenize(text)
            self.doc_lengths.append(len(tokens))

            freqs: dict[str, int] = {}
            for token in tokens:
                freqs[token] = freqs.get(token, 0) + 1
            self.doc_term_freqs.append(freqs)

        self.avg_doc_len = float(sum(self.doc_lengths)) / max(self.corpus_size, 1)

        doc_counts: dict[str, int] = {}
        for freqs in self.doc_term_freqs:
            for token in freqs:
                doc_counts[token] = doc_counts.get(token, 0) + 1

        for token, count in doc_counts.items():
            self.idf[token] = math.log(
                (self.corpus_size - count + 0.5) / (count + 0.5) + 1.0
            )

    def search(
        self,
        query: str,
        query_embedding: np.ndarray,
        top_k: int,
    ) -> list[RetrievedChunk]:
        if not query or self.corpus_size == 0:
            return []

        # BM25 explicitly operates on the raw text string query
        query_tokens = self._tokenize(query)
        scores = np.zeros(self.corpus_size)

        for idx in range(self.corpus_size):
            doc_len = self.doc_lengths[idx]
            freqs = self.doc_term_freqs[idx]
            score = 0.0

            for token in query_tokens:
                if token in freqs:
                    tf = freqs[token]
                    idf = self.idf.get(token, 0.0)
                    numerator = tf * (self.k1 + 1.0)
                    denominator = tf + self.k1 * (
                        1.0 - self.b + self.b * (doc_len / self.avg_doc_len)
                    )
                    score += idf * (numerator / denominator)
            scores[idx] = score

        top_indices = np.argsort(scores)[::-1][:top_k]

        results = []
        for idx in top_indices:
            if scores[idx] <= 0.0:
                continue
            results.append(
                RetrievedChunk(
                    chunk=self.chunks[idx].chunk,
                    retrieval_score=float(scores[idx]),
                    final_score=float(scores[idx]),
                )
            )
        return results

    def save(self, path: Path) -> None:
        path.mkdir(parents=True, exist_ok=True)
        state = {
            "k1": self.k1,
            "b": self.b,
            "chunks": self.chunks,
            "corpus_size": self.corpus_size,
            "avg_doc_len": self.avg_doc_len,
            "doc_lengths": self.doc_lengths,
            "doc_term_freqs": self.doc_term_freqs,
            "idf": self.idf,
        }
        with open(path / "bm25.pkl", "wb") as f:
            pickle.dump(state, f)

    def load(self, path: Path) -> None:
        with open(path / "bm25.pkl", "rb") as f:
            state = pickle.load(f)
        self.k1 = state["k1"]
        self.b = state["b"]
        self.chunks = state["chunks"]
        self.corpus_size = state["corpus_size"]
        self.avg_doc_len = state["avg_doc_len"]
        self.doc_lengths = state["doc_lengths"]
        self.doc_term_freqs = state["doc_term_freqs"]
        self.idf = state["idf"]


class HybridRetriever(Retriever):
    def __init__(self, rrf_k: int = 60, pool_factor: int = 3):
        self.faiss = FAISSRetriever()
        self.bm25 = BM25Retriever()
        self.rrf_k = rrf_k
        self.pool_factor = pool_factor

    def add_documents(self, chunks: list[EmbeddedChunk]) -> None:
        self.faiss.add_documents(chunks)
        self.bm25.add_documents(chunks)

    def _get_chunk_key(self, chunk: Chunk) -> tuple[str, int | None, int]:
        return (
            chunk.filename,
            chunk.page_number,
            chunk.chunk_index,
        )

    def search(
        self,
        query: str,
        query_embedding: np.ndarray,
        top_k: int,
    ) -> list[RetrievedChunk]:
        # Configurable expansion limits for deep pooling candidate sets
        candidate_pool_size = max(20, top_k * self.pool_factor)

        # lists of retrieved chunks with respective raw retrieval scores.
        faiss_candidates = self.faiss.search(
            query, query_embedding, top_k=candidate_pool_size
        )
        bm25_candidates = self.bm25.search(
            query, query_embedding, top_k=candidate_pool_size
        )

        rrf_scores: dict[tuple[str, int | None, int], float] = {}
        chunk_mapping: dict[tuple[str, int | None, int], Chunk] = {}

        # Reciprocal Rank Fusion Execution using stable composite tuple mapping
        for rank, candidate in enumerate(faiss_candidates):
            key = self._get_chunk_key(candidate.chunk)
            chunk_mapping[key] = candidate.chunk
            rrf_scores[key] = rrf_scores.get(key, 0.0) + (1.0 / (self.rrf_k + rank + 1))

        for rank, candidate in enumerate(bm25_candidates):
            key = self._get_chunk_key(candidate.chunk)
            chunk_mapping[key] = candidate.chunk
            rrf_scores[key] = rrf_scores.get(key, 0.0) + (1.0 / (self.rrf_k + rank + 1))

        sorted_candidates = sorted(
            rrf_scores.items(), key=lambda item: item[1], reverse=True
        )[:top_k]

        results = []
        for key, score in sorted_candidates:
            results.append(
                RetrievedChunk(
                    chunk=chunk_mapping[key],
                    retrieval_score=float(score),
                    final_score=float(score),  # will be overridden by reranker later
                )
            )
        return results

    def save(self, path: Path) -> None:
        self.faiss.save(path / "faiss")
        self.bm25.save(path / "bm25")

    def load(self, path: Path) -> None:
        self.faiss.load(path / "faiss")
        self.bm25.load(path / "bm25")
