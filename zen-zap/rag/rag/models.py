from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np


@dataclass(slots=True)
class Document:
    """
    Represents one uploaded document.
    """

    id: str
    path: Path
    filename: str

    pages: list[Page]

    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def text(self):
        return "\n".join([page.text for page in self.pages])


@dataclass(slots=True)
class Page:
    number: int
    text: str


@dataclass(slots=True)
class Query:
    """
    Represents a user query.
    """

    text: str

    top_k: int = 5

    filters: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class Chunk:
    """
    Represents one chunk produced from a document.
    Stores the document ID instead of the document.
    The document is looked up when needed.
    """

    id: str
    filename: str
    document_id: str
    text: str

    chunk_index: int

    page_number: int | None = None
    section: str | None = None

    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class EmbeddedChunk:
    """
    A chunk together with its embedding vector.
    """

    chunk: Chunk
    embedding: np.ndarray


@dataclass(slots=True)
class RetrievedChunk:
    """
    A retrieved chunk together with retrieval scores.
    """

    chunk: Chunk

    retrieval_score: float | None = None
    rerank_score: float | None = None
    final_score: float | None = None
    retrieval_rank: int | None = None


@dataclass(slots=True)
class Citation:
    """
    Represents one citation used in the answer.
    """

    filename: str

    page_number: int | None = None
    section: str | None = None
    doc_id: str | None = None
    chunk_id: str | None = None


@dataclass(slots=True)
class Answer:
    """
    Final response returned by the RAG pipeline.
    """

    question: str

    answer: str

    retrieved_chunks: list[RetrievedChunk] = field(default_factory=list)

    citations: list[Citation] = field(default_factory=list)

    latency: float | None = None

    prompt_tokens: int | None = None
    completion_tokens: int | None = None


@dataclass(slots=True)
class GenerationRequest:
    """
    Generation request to the LLM.
    """

    system_prompt: str
    user_prompt: str
    temperature: float = 0.2
    max_output_tokens: int = 1024
