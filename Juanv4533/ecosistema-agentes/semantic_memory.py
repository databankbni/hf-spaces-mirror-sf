#!/usr/bin/env python3
"""
Semantic memory using LanceDB for code embeddings.
"""
import os
import json
import numpy as np
from pathlib import Path
from typing import List, Dict, Any, Optional
import lancedb
from sentence_transformers import SentenceTransformer

# Initialize LanceDB (embedded)
DB_PATH = os.getenv("LANCEDB_PATH", "./.lancedb")
db = lancedb.connect(DB_PATH)

# Table name
TABLE_NAME = "code_embeddings"

# Embedding model (lightweight, 384-dim)
EMBED_MODEL = SentenceTransformer('all-MiniLM-L6-v2')
VECTOR_SIZE = 384

def init_db():
    """Create table if not exists."""
    try:
        table = db.open_table(TABLE_NAME)
    except Exception:
        # Create table with schema
        schema = {
            "id": "int64",
            "path": "string",
            "content": "string",
            "vector": f"list<float>{VECTOR_SIZE}"
        }
        table = db.create_table(TABLE_NAME, schema=schema)
        # Create index on vector column for faster search
        table.create_index("vector", metric="cosine")
    return table

TABLE = init_db()

def embed_text(text: str) -> List[float]:
    """Return embedding vector."""
    emb = EMBED_MODEL.encode([text], normalize_embeddings=True)[0]
    return emb.tolist()

def add_code_file(file_path: str, content: str):
    """Add or update a code file embedding."""
    # Avoid adding huge files
    if len(content) > 100000:  # 100k chars limit
        content = content[:100000]
    vector = embed_text(content)
    # Determine if exists
    # Simple approach: delete by path then insert (upsert)
    try:
        TABLE.delete(f"path = '{file_path}'")
    except Exception:
        pass
    TABLE.add([
        {
            "id": int(np.random.randint(1, 2**31)),  # simple unique id
            "path": file_path,
            "content": content,
            "vector": vector
        }
    ])

def index_codebase(root_dir: str, extensions: List[str] = None):
    """Walk the directory and index code files."""
    if extensions is None:
        extensions = [".py", ".js", ".ts", ".json", ".yaml", ".yml", ".md", ".txt"]
    root = Path(root_dir)
    for ext in extensions:
        for file_path in root.rglob(f"*{ext}"):
            # Skip hidden directories and common ignore patterns
            if any(part.startswith('.') for part in file_path.parts):
                continue
            try:
                content = file_path.read_text(encoding='utf-8', errors='ignore')
                add_code_file(str(file_path), content)
            except Exception as e:
                print(f"Failed to index {file_path}: {e}")

def query_similar(query_text: str, top_k: int = 5) -> List[Dict[str, Any]]:
    """Return top-k similar code snippets."""
    vector = embed_text(query_text)
    # LanceDB search
    results = TABLE.search(vector).limit(top_k).to_list()
    # Format output
    out = []
    for r in results:
        out.append({
            "path": r["path"],
            "content": r["content"],
            "score": float(r.get('_distance', 0.0))  # distance; lower is better
        })
    return out

if __name__ == "__main__":
    # Simple CLI for indexing
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--index", action="store_true", help="Index the current workspace")
    parser.add_argument("--query", type=str, help="Query text for similarity search")
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()
    if args.index:
        print("Indexing workspace...")
        index_codebase(".")
        print("Indexing complete.")
    if args.query:
        results = query_similar(args.query, args.top_k)
        print(f"Top {len(results)} results:")
        for r in results:
            print(f"- {r['path']} (score: {r['score']:.4f})")
            print(r['content'][:200] + ("..." if len(r['content']) > 200 else ""))
            print()