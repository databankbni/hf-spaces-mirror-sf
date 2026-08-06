"""Build ChromaDB vector index from knowledge markdown files."""

from __future__ import annotations

import re
from pathlib import Path

import chromadb
from chromadb.utils import embedding_functions

BACKEND_ROOT = Path(__file__).resolve().parent.parent
KNOWLEDGE_DIR = BACKEND_ROOT / "data" / "knowledge"
CHROMA_DIR = BACKEND_ROOT / "data" / "chroma"
COLLECTION_NAME = "aryvv_knowledge"
CHUNK_SIZE = 600


def chunk_markdown(text: str, source: str) -> list[tuple[str, str]]:
    sections = re.split(r"(?=^#+\s)", text, flags=re.MULTILINE)
    chunks: list[tuple[str, str]] = []
    for section in sections:
        section = section.strip()
        if not section:
            continue
        if len(section) <= CHUNK_SIZE:
            chunks.append((source, section))
        else:
            paragraphs = section.split("\n\n")
            current = ""
            idx = 0
            for para in paragraphs:
                if len(current) + len(para) > CHUNK_SIZE and current:
                    chunks.append((f"{source}#{idx}", current.strip()))
                    idx += 1
                    current = para
                else:
                    current = f"{current}\n\n{para}".strip()
            if current:
                chunks.append((f"{source}#{idx}", current.strip()))
    return chunks


def main() -> None:
    if not KNOWLEDGE_DIR.exists():
        print(f"Knowledge dir not found: {KNOWLEDGE_DIR}")
        return

    CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    ef = embedding_functions.SentenceTransformerEmbeddingFunction(model_name="all-MiniLM-L6-v2")

    try:
        client.delete_collection(COLLECTION_NAME)
    except Exception:
        pass

    collection = client.create_collection(name=COLLECTION_NAME, embedding_function=ef)

    all_chunks: list[tuple[str, str]] = []
    for path in sorted(KNOWLEDGE_DIR.rglob("*.md")):
        rel = path.relative_to(KNOWLEDGE_DIR).as_posix()
        text = path.read_text(encoding="utf-8")
        all_chunks.extend(chunk_markdown(text, rel))

    if not all_chunks:
        print("No knowledge chunks found.")
        return

    ids = [f"chunk_{i}" for i in range(len(all_chunks))]
    documents = [c[1] for c in all_chunks]
    metadatas = [{"source": c[0]} for c in all_chunks]

    collection.add(ids=ids, documents=documents, metadatas=metadatas)
    print(f"Indexed {len(all_chunks)} chunks into {CHROMA_DIR}")


if __name__ == "__main__":
    main()
