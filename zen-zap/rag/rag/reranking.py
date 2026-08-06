from abc import ABC, abstractmethod

from sentence_transformers import CrossEncoder

from rag.models import RetrievedChunk


class Reranker(ABC):
    @abstractmethod
    def rerank(
        self,
        query: str,
        chunks: list[RetrievedChunk],
        top_k: int,
    ) -> list[RetrievedChunk]:
        """
        Rerank retrieved candidate chunks for a query and return
        the top-k results in descending relevance order.
        """
        ...


class CrossEncoderReranker(Reranker):
    def __init__(
        self, model_name: str = "BAAI/bge-reranker-base", batch_size: int = 16
    ):
        """
        Initialize the Cross-Encoder model.
        Using BAAI/bge-reranker-base as a highly accurate, lightweight baseline.
        """
        self.model = CrossEncoder(model_name)
        self.batch_size = batch_size

    def _score_chunks(
        self,
        query: str,
        chunks: list[RetrievedChunk],
    ) -> list[float]:
        """
        Compute alignment scores for all query-chunk pairs simultaneously.
        """
        if not chunks:
            return []

        # simultaneous pairs: [Query, Text Content]
        pairs = [[query, chunk.chunk.text] for chunk in chunks]

        raw_scores = self.model.predict(pairs, batch_size=self.batch_size)

        return [float(score) for score in raw_scores]

    def rerank(
        self,
        query: str,
        chunks: list[RetrievedChunk],
        top_k: int,
    ) -> list[RetrievedChunk]:
        """
        Rerank incoming hybrid-fused candidates and isolate the top-k results.
        """
        if not chunks:
            return []

        if top_k <= 0:
            raise ValueError("top_k must be a positive integer")

        if top_k > len(chunks):
            top_k = len(chunks)

        scores = self._score_chunks(query, chunks)

        for chunk, score in zip(chunks, scores):
            chunk.rerank_score = score
            chunk.final_score = score

        sorted_chunks = sorted(
            chunks,
            key=lambda x: x.final_score if x.final_score is not None else -float("inf"),
            reverse=True,
        )

        return sorted_chunks[:top_k]
