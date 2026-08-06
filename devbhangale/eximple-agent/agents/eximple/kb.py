import os
import re
import math
import logging
from pathlib import Path

logger = logging.getLogger("eximple-agent")

class KnowledgeBase:
    def __init__(self, kb_dir: str):
        self.kb_dir = Path(kb_dir)
        self.chunks = [] # list of {"file": str, "section": str, "text": str, "tokens": set}
        self.df = {}     # document frequencies
        self.load_and_index()

    def tokenize(self, text: str) -> list[str]:
        # Simple tokenization: lowercase alphanumeric words
        words = re.findall(r'[a-zA-Z0-9]+', text.lower())
        # Remove common stopwords to focus on semantic content
        stopwords = {"the", "a", "an", "and", "or", "but", "is", "are", "was", "were", "to", "in", "at", "for", "with", "of", "on"}
        return [w for w in words if w not in stopwords]

    def load_and_index(self):
        if not self.kb_dir.exists():
            logger.warning(f"[KB] Directory not found: {self.kb_dir}")
            return

        md_files = list(self.kb_dir.glob("*.md"))
        logger.info(f"[KB] Loading {len(md_files)} files from {self.kb_dir}")

        for filepath in md_files:
            try:
                content = filepath.read_text(encoding="utf-8")
                # Split by Markdown headings (## or ###) to form semantic chunks
                sections = re.split(r'\n(?=##+ )', content)
                filename = filepath.name

                for sec in sections:
                    lines = sec.strip().split("\n")
                    header = lines[0].replace("#", "").strip() if lines else "General"
                    text = sec.strip()
                    
                    if len(text) < 30: # Skip empty or header-only sections
                        continue
                        
                    tokens = self.tokenize(text)
                    self.chunks.append({
                        "file": filename,
                        "section": header,
                        "text": text,
                        "tokens": set(tokens)
                    })
            except Exception as e:
                logger.error(f"[KB] Failed to load {filepath.name}: {e}")

        # Compute document frequencies
        num_docs = len(self.chunks)
        for chunk in self.chunks:
            for token in chunk["tokens"]:
                self.df[token] = self.df.get(token, 0) + 1
        
        logger.info(f"[KB] Indexed {len(self.chunks)} semantic chunks successfully.")

    def search(self, query: str, top_n: int = 2) -> str:
        query_tokens = self.tokenize(query)
        if not query_tokens:
            return "No matching terms found in query."

        scores = []
        for i, chunk in enumerate(self.chunks):
            score = 0.0
            for token in query_tokens:
                # Direct match
                if token in chunk["tokens"]:
                    tf = 1.0
                    idf = math.log((len(self.chunks) + 1) / (self.df.get(token, 0) + 0.5))
                    score += tf * idf
                else:
                    # Fuzzy match (e.g. 'finance' matches 'financing' or 'loans' matches 'loan')
                    for c_token in chunk["tokens"]:
                        if (len(token) > 3 and token in c_token) or (len(c_token) > 3 and c_token in token):
                            tf = 0.7 # Slight discount for fuzzy/substring matches
                            idf = math.log((len(self.chunks) + 1) / (self.df.get(c_token, 0) + 0.5))
                            score += tf * idf
                            break
            if score > 0:
                scores.append((score, chunk))

        scores.sort(key=lambda x: x[0], reverse=True)
        top_chunks = [item[1] for item in scores[:top_n]]

        if not top_chunks:
            return "No relevant information information found in the Eximple knowledge base."

        results = []
        for c in top_chunks:
            results.append(f"--- [Source: {c['file']} - {c['section']}] ---\n{c['text']}")

        return "\n\n".join(results)
