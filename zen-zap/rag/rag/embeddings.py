from __future__ import annotations

import os
from abc import ABC, abstractmethod

import dotenv
import numpy as np
from sentence_transformers import SentenceTransformer

from rag.config import EMBEDDING_MODEL
from rag.models import Chunk, EmbeddedChunk

dotenv.load_dotenv()
HF_TOKEN = os.getenv("HF_TOKEN")


class EmbeddingProvider(ABC):
    """
    Base interface for embedding providers.
    """

    @abstractmethod
    def embed_documents(
        self,
        chunks: list[Chunk],
    ) -> list[EmbeddedChunk]:
        raise NotImplementedError

    @abstractmethod
    def embed_query(
        self,
        query: str,
    ) -> np.ndarray:
        raise NotImplementedError


class SentenceTransformerProvider(EmbeddingProvider):
    def __init__(
        self,
        model_name: str = EMBEDDING_MODEL,
        batch_size: int = 32,
    ):
        self.model_name = model_name
        self.model = SentenceTransformer(model_name)
        self.batch_size = batch_size

    # we normalize embeddings so that we have good semantic similarity
    # cosine similarity and dot products practically become the same now

    def embed_documents(
        self,
        chunks: list[Chunk],
    ) -> list[EmbeddedChunk]:

        texts = [chunk.text for chunk in chunks]

        embeddings = self.model.encode(
            texts,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
            batch_size=self.batch_size,
        )

        return [
            EmbeddedChunk(
                chunk=chunk,
                embedding=embedding,
            )
            for chunk, embedding in zip(
                chunks,
                embeddings,
            )
        ]

    def embed_query(
        self,
        query: str,
    ) -> np.ndarray:

        embedding = self.model.encode(
            query,
            convert_to_numpy=True,
            normalize_embeddings=True,
            batch_size=self.batch_size,
        )

        return embedding
