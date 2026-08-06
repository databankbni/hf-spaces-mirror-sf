"""
Lightweight RAG Pipeline — no ChromaDB, no PyTorch, no ONNX
=============================================================
Uses:
  • Google text-embedding-004 for embeddings (via existing API key)
  • Pure numpy cosine-similarity for retrieval
  • In-memory list as the vector store

Memory footprint: ~0 MB extra (numpy is already a transitive dep of gradio).
Rebuilds from .md files at every cold start — takes ~3-5 seconds for our KB size.
"""

import os
import glob
import numpy as np
from google.genai import types
from config import client, EMBED_MODEL

CHUNK_SIZE    = 400   # characters
CHUNK_OVERLAP = 60


# ---------------------------------------------------------------------------
# In-memory vector store (replaces ChromaDB)
# ---------------------------------------------------------------------------

class _VectorStore:
    """Minimal cosine-similarity store backed by numpy arrays."""

    def __init__(self):
        self.documents:  list[str]  = []
        self.embeddings: list       = []   # list of 1-D numpy arrays
        self.metadatas:  list[dict] = []

    def add(self, documents, embeddings, metadatas):
        for doc, emb, meta in zip(documents, embeddings, metadatas):
            self.documents.append(doc)
            self.embeddings.append(np.array(emb, dtype=np.float32))
            self.metadatas.append(meta)

    def query(self, query_embedding: list[float], top_k: int = 3):
        if not self.embeddings:
            return []
        q   = np.array(query_embedding, dtype=np.float32)
        mat = np.stack(self.embeddings)           # (N, D)
        # cosine similarity
        norms = np.linalg.norm(mat, axis=1) * np.linalg.norm(q) + 1e-10
        sims  = (mat @ q) / norms
        top_k  = min(top_k, len(sims))
        idx   = np.argsort(sims)[-top_k:][::-1]
        return [(self.documents[i], self.metadatas[i]) for i in idx]

    def count(self) -> int:
        return len(self.documents)


_store = _VectorStore()
_initialised = False


# ---------------------------------------------------------------------------
# Text chunking
# ---------------------------------------------------------------------------

def _chunk_text(text: str) -> list[str]:
    chunks, start = [], 0
    text = text.strip()
    while start < len(text):
        end   = min(start + CHUNK_SIZE, len(text))
        chunk = text[start:end]
        if end < len(text):
            for sep in ["\n\n", "\n", ". ", "? ", "! "]:
                idx = chunk.rfind(sep)
                if idx > CHUNK_SIZE // 2:
                    chunk = text[start : start + idx + len(sep)]
                    end   = start + idx + len(sep)
                    break
        cleaned = chunk.strip()
        if len(cleaned) > 30:
            chunks.append(cleaned)
        
        if end >= len(text):
            break
            
        start = end - CHUNK_OVERLAP
    return chunks


# ---------------------------------------------------------------------------
# Embedding helper
# ---------------------------------------------------------------------------

def _embed(text: str, task_type: str = "retrieval_document") -> list[float]:
    resp = client.models.embed_content(
        model=EMBED_MODEL,
        contents=text,
        config=types.EmbedContentConfig(task_type=task_type),
    )
    return resp.embeddings[0].values


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def init_rag(kb_dir: str | None = None) -> None:
    """Load .md files, embed chunks, populate the in-memory vector store."""
    global _initialised

    if _initialised:
        return

    if kb_dir is None:
        kb_dir = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "knowledge_base",
        )

    md_files = sorted(glob.glob(os.path.join(kb_dir, "*.md")))
    if not md_files:
        print(f"[RAG] Warning: no .md files found in {kb_dir}")
        _initialised = True
        return

    all_docs, all_embs, all_meta = [], [], []

    for filepath in md_files:
        fname = os.path.basename(filepath)
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()

        for chunk in _chunk_text(content):
            all_docs.append(chunk)
            all_embs.append(_embed(chunk, task_type="retrieval_document"))
            all_meta.append({"source": fname})

    _store.add(all_docs, all_embs, all_meta)
    _initialised = True
    print(f"[RAG] Indexed {len(all_docs)} chunks from {len(md_files)} files.")


def query_rag(question: str, top_k: int = 3) -> str:
    """Return a formatted string of the top-k most relevant passages."""
    if _store.count() == 0:
        return ""

    q_emb    = _embed(question, task_type="retrieval_query")
    results  = _store.query(q_emb, top_k=top_k)

    if not results:
        return ""

    parts = [f"[Source: {meta['source']}]\n{doc}" for doc, meta in results]
    return "\n\n---\n\n".join(parts)
