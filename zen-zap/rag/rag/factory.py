# place where we can swap components as necessary

from __future__ import annotations

from rag.chunking import CharacterChunker, RecursiveCharacterChunker  # noqa: F401
from rag.embeddings import SentenceTransformerProvider
from rag.generation import Generator
from rag.ingestion import DocumentLoader
from rag.llm import GeminiProvider
from rag.pipeline import RAGPipeline
from rag.reranking import CrossEncoderReranker
from rag.retrieval import BM25Retriever, FAISSRetriever, HybridRetriever  # noqa: F401


def create_pipeline() -> RAGPipeline:
    """
    Create a fully configured RAG pipeline.
    """

    loader = DocumentLoader()
    chunker = RecursiveCharacterChunker()
    embedder = SentenceTransformerProvider()
    retriever = HybridRetriever()
    reranker = CrossEncoderReranker()
    llm = GeminiProvider()
    generator = Generator(llm)

    return RAGPipeline(
        loader=loader,
        chunker=chunker,
        embedder=embedder,
        retriever=retriever,
        reranker=reranker,
        generator=generator,
    )
