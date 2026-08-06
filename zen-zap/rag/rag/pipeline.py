from __future__ import annotations

from pathlib import Path

from rag.cache import EmbeddingCache
from rag.chunking import Chunker
from rag.embeddings import EmbeddingProvider
from rag.generation import Generator
from rag.ingestion import DocumentLoader
from rag.models import Answer, RetrievedChunk
from rag.reranking import CrossEncoderReranker
from rag.retrieval import Retriever


class RAGPipeline:
    """
    Coordinates all components of the RAG system.
    """

    def __init__(
        self,
        loader: DocumentLoader,
        chunker: Chunker,
        embedder: EmbeddingProvider,
        retriever: Retriever,
        reranker: CrossEncoderReranker,
        generator: Generator,
    ):
        self.loader = loader
        self.chunker = chunker
        self.embedder = embedder
        self.retriever = retriever
        self.reranker = reranker
        self.generator = generator
        self.cache = EmbeddingCache()

    def index_documents(
        self,
        paths: list[Path],
    ) -> None:
        """
        Loads, chunks, embeds and indexes all documents.
        """

        embedded_chunks = []

        for path in paths:
            document = self.loader.load(path)

            embedded = self.cache.load(document.text)

            if embedded is None:
                print(f"{path.name:<25} [Embedding]")

                chunks = self.chunker.chunk(document)

                embedded = self.embedder.embed_documents(chunks)

                self.cache.save(
                    document.text,
                    embedded,
                )
            else:
                print(f"{path.name:<25} [Cache Hit]")

            embedded_chunks.extend(embedded)

        self.retriever.add_documents(embedded_chunks)

    def retrieve(
        self,
        question: str,
        top_k: int = 8,
    ) -> list[RetrievedChunk]:
        """
        Retrieve and rerank candidate chunks for a given question with synchronized logs.
        """
        query_embedding = self.embedder.embed_query(question)

        candidate_pool_size = min(25, max(15, top_k * 2))

        candidates = self.retriever.search(
            query_embedding=query_embedding,
            top_k=candidate_pool_size,
            query=question,
        )

        for rank, chunk in enumerate(candidates, start=1):
            chunk.retrieval_rank = rank

        print("\n" + " " * 30)
        print(f"DIAGNOSTIC: EXACT POOL SENT TO CE RERANKING (Count: {len(candidates)})")
        print(f"Query: '{question}'")
        print("=" * 80)
        for i, c in enumerate(candidates, start=1):
            snippet = c.chunk.text[:120].replace("\n", " ")
            print(
                f"[{i:02d}] RRF Score: {c.retrieval_score:.4f} | File: {c.chunk.filename:<12} | Snippet: {snippet}..."
            )
        print("=" * 80)

        reranked = self.reranker.rerank(
            query=question,
            chunks=candidates,
            top_k=top_k,
        )

        print("\n" + " " * 30)
        print(f"DIAGNOSTIC: FINAL POST-CE SELECTION (Count: {len(reranked)})")
        print("=" * 80)
        for i, c in enumerate(reranked, start=1):
            snippet = c.chunk.text[:120].replace("\n", " ")
            ret_score = c.retrieval_score if c.retrieval_score is not None else 0.0
            rr_score = c.rerank_score if c.rerank_score is not None else 0.0
            print(
                f"[{i:02d}] Orig Rank: {c.retrieval_rank:<2} | RRF Score: {ret_score:.4f} | CE Logit: {rr_score:.4f} | File: {c.chunk.filename:<12} | Snippet: {snippet}..."
            )
        print("=" * 80)

        print("\n" + " " * 30)
        print("=== EXACT CONTEXT PAYLOAD SENT TO GENERATOR ===")
        print("=" * 80)
        for rank, result in enumerate(reranked, start=1):
            ret_score = (
                result.retrieval_score if result.retrieval_score is not None else 0.0
            )
            rr_score = result.rerank_score if result.rerank_score is not None else 0.0
            print(
                f"[{rank}] File: {result.chunk.filename} | RRF: {ret_score:.4f} | CE: {rr_score:.4f}"
            )
            print(f"Text Content:\n{result.chunk.text[:250].strip()}\n")
            print("-" * 50)
        print("=" * 80 + "\n")

        return reranked

    def generate(
        self,
        question: str,
        retrieved_chunks: list[RetrievedChunk],
    ) -> Answer:
        """
        Generate an answer from the retrieved chunks.
        """

        return self.generator.generate(
            question=question,
            retrieved_chunks=retrieved_chunks,
        )

    def query(
        self,
        question: str,
        top_k: int = 8,
    ) -> Answer:
        """
        Query the indexed documents.
        """

        retrieved_chunks = self.retrieve(question, top_k)

        return self.generate(
            question=question,
            retrieved_chunks=retrieved_chunks,
        )
