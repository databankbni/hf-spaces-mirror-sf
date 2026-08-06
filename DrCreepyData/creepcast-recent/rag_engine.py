import os
import json
import re
import numpy as np

try:
    import faiss
    FAISS_AVAILABLE = True
except ImportError:
    FAISS_AVAILABLE = False

from sentence_transformers import SentenceTransformer

INDEX_DIR = "cache"
STORY_INDEX_PATH = os.path.join(INDEX_DIR, "faiss_index")
EPISODE_INDEX_PATH = os.path.join(INDEX_DIR, "episode_index")

# Bi-encoder for retrieval (512-token limit, retrieval-optimised)
BI_ENCODER_MODEL = "BAAI/bge-small-en-v1.5"
# Cross-encoder for re-ranking top candidates
CROSS_ENCODER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"
# BGE models work best with this instruction prefix on queries
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

# Flairs that are community/meta posts, not actual stories
EXCLUDED_FLAIRS = {
    "Need Help", "Offering Help", "Writing Help", "Story Shoutout",
    "Fan Story Discussion", "Mod Announcement", "Publishing Announcement",
    "Prompt (MOD APPROVED)",
}

# Unix timestamp boundaries — r/TalesFromTheCreeps launched Dec 7 2025
# Dec 1 2025 = 1764565200 | Mar 1 2026 = 1772341200
ERA_RANGES = {
    "All stories":                 (None,       None),
    "Early (Dec 2025 – Feb 2026)": (1764565200, 1772341200),
    "Recent (Mar 2026+)":          (1772341200, None),
}


class CreepcastRAG:
    def __init__(self, model_name=BI_ENCODER_MODEL):
        print(f"Loading embedding model: {model_name}")
        self.model = SentenceTransformer(model_name)
        self._cross_encoder = None

        self.story_index = None
        self.posts = []
        self.chunk_to_post = []
        self.dim = None
        self.bm25 = None

        self.episode_index = None
        self.episodes_data = []
        self.ep_chunk_to_episode: list[int] = []

    # ------------------------------------------------------------------
    # Cross-encoder (lazy-loaded on first search)
    # ------------------------------------------------------------------

    @property
    def cross_encoder(self):
        if self._cross_encoder is None:
            print("Loading re-ranking model…")
            from sentence_transformers import CrossEncoder
            self._cross_encoder = CrossEncoder(CROSS_ENCODER_MODEL, max_length=512)
        return self._cross_encoder

    # ------------------------------------------------------------------
    # Encoding helpers
    # ------------------------------------------------------------------

    def _encode_query(self, query):
        """Encode a search query with the BGE instruction prefix."""
        return self.model.encode(
            [f"{BGE_QUERY_PREFIX}{query}"],
            normalize_embeddings=True,
            convert_to_numpy=True,
        ).astype(np.float32)

    def _encode_passages(self, texts, show_progress=True):
        """Encode story/episode passages (no prefix needed)."""
        return self.model.encode(
            texts,
            show_progress_bar=show_progress,
            batch_size=64,
            normalize_embeddings=True,
            convert_to_numpy=True,
        ).astype(np.float32)

    def _rerank(self, query, candidates, passage_key="selftext", top_k=None):
        """
        Re-rank candidates with the cross-encoder.
        Returns candidates sorted by cross-encoder score (sigmoid-normalised to 0-1).
        """
        if not candidates:
            return candidates

        pairs = [
            [query, f"{c.get('title', '')} {(c.get(passage_key) or '')[:500]}"]
            for c in candidates
        ]
        try:
            scores = self.cross_encoder.predict(pairs, show_progress_bar=False)
        except Exception as e:
            print(f"Re-ranking failed, falling back to bi-encoder scores: {e}")
            return candidates[:top_k] if top_k else candidates

        ranked = sorted(zip(scores, candidates), key=lambda x: x[0], reverse=True)

        # Min-max normalize within the batch so the best result ≈ 100%
        # (sigmoid collapses weak cross-encoder scores to ~0% — min-max keeps results meaningful)
        score_vals = [float(s) for s, _ in ranked]
        s_min, s_max = min(score_vals), max(score_vals)
        s_range = s_max - s_min if s_max != s_min else 1.0

        result = []
        for score, post in ranked[:top_k] if top_k else ranked:
            post = dict(post)
            post["similarity_score"] = (float(score) - s_min) / s_range
            result.append(post)
        return result

    # ------------------------------------------------------------------
    # Chunking
    # ------------------------------------------------------------------

    def _chunk_text(self, text: str, title: str = "", chunk_size: int = 1200, overlap: int = 200) -> list[str]:
        """
        Paragraph-aware chunking. Splits on double-newlines first so chunks
        don't straddle scene/paragraph breaks. Falls back to character sliding
        window for very long paragraphs. Appends the title suffix so every
        chunk carries topical context for the bi-encoder.
        """
        paragraphs = [p.strip() for p in re.split(r"\n\n+", text) if p.strip()]

        chunks: list[str] = []
        current = ""
        for para in paragraphs:
            # If a single paragraph exceeds chunk_size, split it further
            if len(para) > chunk_size:
                sub_start = 0
                while sub_start < len(para):
                    sub_end = min(sub_start + chunk_size, len(para))
                    sub = para[sub_start:sub_end].strip()
                    if current:
                        if len(current) + len(sub) + 2 <= chunk_size + overlap:
                            current += "\n\n" + sub
                        else:
                            chunks.append(f"{current} {title}".strip())
                            current = sub
                    else:
                        current = sub
                    sub_start += chunk_size - overlap
                continue

            if len(current) + len(para) + 2 > chunk_size and current:
                chunks.append(f"{current} {title}".strip())
                # Keep overlap by retaining the tail of current
                current = current[-overlap:].strip() + "\n\n" + para if overlap else para
            else:
                current = (current + "\n\n" + para).strip() if current else para

        if current:
            chunks.append(f"{current} {title}".strip())

        return chunks if chunks else [title]

    def _chunk_story(self, post, chunk_size=1200, overlap=200):
        title = post.get("title", "")
        flair = (post.get("flair") or "").strip()
        body = (post.get("selftext") or "").strip()
        if not body:
            return [title]
        # Prefix flair so genre signals are embedded in every chunk
        title_with_flair = f"[{flair}] {title}" if flair else title
        return self._chunk_text(body, title=title_with_flair, chunk_size=chunk_size, overlap=overlap)

    def build_bm25_index(self, posts=None):
        """Build BM25 sparse index from post texts (fast, no GPU needed)."""
        try:
            from rank_bm25 import BM25Okapi
        except ImportError:
            print("rank_bm25 not installed — skipping BM25")
            return self
        posts = posts or self.posts
        corpus = []
        for p in posts:
            text = f"{p.get('flair','')} {p.get('title','')} {p.get('selftext','')}"
            corpus.append(re.findall(r'\w+', text.lower()))
        self.bm25 = BM25Okapi(corpus)
        print(f"BM25 index built: {len(corpus)} documents")
        return self

    def _rrf_fusion(self, dense_ranks: dict, sparse_ranks: dict, all_indices: set, k: int = 60) -> dict:
        """Reciprocal Rank Fusion: combine dense + sparse ranked lists."""
        scores = {}
        fallback = len(dense_ranks) + len(sparse_ranks) + 1
        for idx in all_indices:
            d = 1.0 / (k + dense_ranks.get(idx, fallback))
            s = 1.0 / (k + sparse_ranks.get(idx, fallback))
            scores[idx] = d + s
        return scores

    def _popularity_boost(self, results: list, weight: float = 0.0) -> list:
        """
        Blend cross-encoder similarity with post popularity (upvotes + comments).
        weight=0 → pure relevance, weight=1 → pure popularity.
        """
        if not results or weight <= 0:
            return results
        max_score = max(r.get("score", 0) for r in results) or 1
        max_comments = max(r.get("num_comments", 0) for r in results) or 1
        for r in results:
            pop = (r.get("score", 0) / max_score * 0.7 +
                   r.get("num_comments", 0) / max_comments * 0.3)
            sim = r.get("similarity_score", 0)
            r["similarity_score"] = (1 - weight) * sim + weight * pop
        results.sort(key=lambda x: x["similarity_score"], reverse=True)
        return results

    # ------------------------------------------------------------------
    # Build indices
    # ------------------------------------------------------------------

    def build_index(self, posts):
        """Embed all story chunks and build the FAISS story index."""
        if not posts:
            print("No posts to index — skipping.")
            return self

        self.posts = posts
        all_texts = []
        self.chunk_to_post = []

        for post_idx, post in enumerate(posts):
            for chunk_text in self._chunk_story(post):
                all_texts.append(chunk_text)
                self.chunk_to_post.append(post_idx)

        print(f"Embedding {len(all_texts)} chunks from {len(posts)} stories…")
        embeddings = self._encode_passages(all_texts).astype(np.float32)

        self.dim = embeddings.shape[1]

        if FAISS_AVAILABLE:
            self.story_index = faiss.IndexFlatIP(self.dim)
            self.story_index.add(embeddings)
        else:
            self.story_index = embeddings

        print(f"Story index built: {len(all_texts)} chunks, {len(posts)} stories, dim={self.dim}")
        return self

    def build_episode_index(self, episodes):
        """
        Embed episodes for reverse-search. Episodes with a full source story
        (source_story_text) are chunked into multiple vectors so fine-grained
        passages can be matched; other episodes use a single summary vector.
        """
        if not episodes:
            return self

        self.episodes_data = episodes
        all_texts: list[str] = []
        self.ep_chunk_to_episode: list[int] = []

        for ep_idx, ep in enumerate(episodes):
            title = ep.get("title", "")
            source_text = ep.get("source_story_text", "")

            if source_text:
                # Multi-vector: chunk the full source story
                for chunk in self._chunk_text(source_text, title=title, chunk_size=1200, overlap=200):
                    all_texts.append(chunk)
                    self.ep_chunk_to_episode.append(ep_idx)
            else:
                # Single summary vector for episodes without a source text
                parts = []
                if title:
                    parts.append(title)
                if ep.get("description"):
                    parts.append(ep["description"][:400])
                if ep.get("stories"):
                    parts.append(ep["stories"])
                if ep.get("story_texts"):
                    parts.append(ep["story_texts"][:3000])
                all_texts.append(" ".join(parts))
                self.ep_chunk_to_episode.append(ep_idx)

        print(f"Embedding {len(all_texts)} episode chunks from {len(episodes)} episodes…")
        embeddings = self._encode_passages(all_texts, show_progress=False).astype(np.float32)

        if self.dim is None:
            self.dim = embeddings.shape[1]

        if FAISS_AVAILABLE:
            self.episode_index = faiss.IndexFlatIP(self.dim)
            self.episode_index.add(embeddings)
        else:
            self.episode_index = embeddings

        print(f"Episode index built: {len(all_texts)} chunks, {len(episodes)} episodes")
        return self

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------

    def search(self, query, k=12, era=None, exclude_author=None, popularity_weight=0.0, skip_rerank=False):
        """
        Hybrid retrieval:
          1. FAISS dense + BM25 sparse → Reciprocal Rank Fusion
          2. Cross-encoder re-ranks top-50 candidates
          3. Optional popularity boost (upvotes + comments)
        """
        if self.story_index is None or not self.posts:
            return []

        era_start, era_end = ERA_RANGES.get(era or "All stories", (None, None))
        exclude_lower = exclude_author.lower() if exclude_author else None
        era_active = era and era != "All stories"
        fetch_k = len(self.chunk_to_post) if era_active else min(300, len(self.chunk_to_post))

        # ── Dense retrieval (FAISS) ──────────────────────────────────────────
        qvec = self._encode_query(query)
        if FAISS_AVAILABLE:
            d_scores, d_indices = self.story_index.search(qvec, fetch_k)
            d_scores, d_indices = d_scores[0], d_indices[0]
        else:
            sims = (self.story_index @ qvec.T).squeeze()
            d_indices = np.argsort(-sims)[:fetch_k]
            d_scores = sims[d_indices]

        dense_ranks: dict[int, int] = {}
        rank = 0
        for chunk_idx in d_indices:
            if chunk_idx < 0 or chunk_idx >= len(self.chunk_to_post):
                continue
            post_idx = self.chunk_to_post[int(chunk_idx)]
            if post_idx not in dense_ranks:
                dense_ranks[post_idx] = rank
                rank += 1

        # ── Sparse retrieval (BM25) ──────────────────────────────────────────
        sparse_ranks: dict[int, int] = {}
        if self.bm25 is not None:
            tokens = re.findall(r'\w+', query.lower())
            bm25_scores = self.bm25.get_scores(tokens)
            top_bm25 = int(np.argsort(-bm25_scores)[:min(300, len(self.posts))].tolist().__len__())
            for rank, idx in enumerate(np.argsort(-bm25_scores)[:min(300, len(self.posts))]):
                sparse_ranks[int(idx)] = rank

        # ── RRF fusion ───────────────────────────────────────────────────────
        all_indices = set(dense_ranks.keys()) | set(sparse_ranks.keys())
        rrf_scores = self._rrf_fusion(dense_ranks, sparse_ranks, all_indices)

        # ── Filter + collect candidates ──────────────────────────────────────
        candidates = []
        for post_idx, rrf_score in sorted(rrf_scores.items(), key=lambda x: -x[1]):
            if post_idx >= len(self.posts):
                continue
            post = self.posts[post_idx]
            if exclude_lower and post.get("author", "").lower() == exclude_lower:
                continue
            if post.get("flair", "").strip() in EXCLUDED_FLAIRS:
                continue
            if len((post.get("selftext") or "")) < 500:
                continue
            ts = post.get("created_utc", 0)
            if era_start and ts < era_start:
                continue
            if era_end and ts >= era_end:
                continue
            result = dict(post)
            result["similarity_score"] = rrf_score
            candidates.append(result)
            if len(candidates) >= 50:
                break

        if skip_rerank:
            # Normalise RRF scores to 0-1 for display and return immediately
            max_s = max(c["similarity_score"] for c in candidates) or 1
            for c in candidates:
                c["similarity_score"] = c["similarity_score"] / max_s
            return self._popularity_boost(candidates[:k], weight=popularity_weight)

        reranked = self._rerank(query, candidates, passage_key="selftext", top_k=k)
        return self._popularity_boost(reranked, weight=popularity_weight)

    def search_episodes(self, story_text, k=5):
        """
        Two-stage reverse search: story → matching episodes.
          1. FAISS retrieves top candidates (accounting for chunk-to-episode mapping)
          2. Cross-encoder re-ranks and returns top-k
        """
        if self.episode_index is None or not self.episodes_data:
            return []

        chunk_map = getattr(self, "ep_chunk_to_episode", None)
        n_chunks = len(chunk_map) if chunk_map else len(self.episodes_data)

        qvec = self._encode_query(story_text[:1500])
        fetch_k = min(max(50, len(self.episodes_data) * 3), n_chunks)

        if FAISS_AVAILABLE:
            scores, indices = self.episode_index.search(qvec, fetch_k)
            scores, indices = scores[0], indices[0]
        else:
            sims = (self.episode_index @ qvec.T).squeeze()
            indices = np.argsort(-sims)[:fetch_k]
            scores = sims[indices]

        seen: set[int] = set()
        candidates = []
        for score, chunk_idx in zip(scores, indices):
            if chunk_idx < 0:
                continue
            ep_idx = chunk_map[int(chunk_idx)] if chunk_map else int(chunk_idx)
            if ep_idx >= len(self.episodes_data) or ep_idx in seen:
                continue
            seen.add(ep_idx)
            ep = dict(self.episodes_data[ep_idx])
            ep["similarity_score"] = float(score)
            candidates.append(ep)

        return self._rerank(story_text, candidates, passage_key="description", top_k=k)

    # ------------------------------------------------------------------
    # Save / load
    # ------------------------------------------------------------------

    def save_index(self, story_path=STORY_INDEX_PATH, episode_path=EPISODE_INDEX_PATH):
        os.makedirs(INDEX_DIR, exist_ok=True)

        if self.story_index is not None:
            if FAISS_AVAILABLE:
                faiss.write_index(self.story_index, f"{story_path}.idx")
            else:
                np.save(f"{story_path}.npy", self.story_index)
            with open(f"{story_path}_posts.json", "w", encoding="utf-8") as f:
                json.dump(self.posts, f, ensure_ascii=False)
            with open(f"{story_path}_chunks.json", "w", encoding="utf-8") as f:
                json.dump(self.chunk_to_post, f)

        if self.episode_index is not None:
            if FAISS_AVAILABLE:
                faiss.write_index(self.episode_index, f"{episode_path}.idx")
            else:
                np.save(f"{episode_path}.npy", self.episode_index)
            with open(f"{episode_path}_data.json", "w", encoding="utf-8") as f:
                json.dump(self.episodes_data, f, ensure_ascii=False)
            ep_chunk_map = getattr(self, "ep_chunk_to_episode", None)
            if ep_chunk_map is not None:
                with open(f"{episode_path}_chunks.json", "w", encoding="utf-8") as f:
                    json.dump(ep_chunk_map, f)

        print("Indices saved.")

    def load_index(self, story_path=STORY_INDEX_PATH, episode_path=EPISODE_INDEX_PATH):
        story_ok = self._load_story_index(story_path)
        self._load_episode_index(episode_path)
        return story_ok

    def _load_story_index(self, path=STORY_INDEX_PATH):
        posts_path = f"{path}_posts.json"
        chunks_path = f"{path}_chunks.json"

        if FAISS_AVAILABLE:
            idx_path = f"{path}.idx"
            if not all(os.path.exists(p) for p in [idx_path, posts_path, chunks_path]):
                return False
            self.story_index = faiss.read_index(idx_path)
            self.dim = self.story_index.d
        else:
            npy_path = f"{path}.npy"
            if not all(os.path.exists(p) for p in [npy_path, posts_path, chunks_path]):
                return False
            self.story_index = np.load(npy_path)
            self.dim = self.story_index.shape[1]

        with open(posts_path, "r", encoding="utf-8") as f:
            self.posts = json.load(f)
        with open(chunks_path, "r", encoding="utf-8") as f:
            self.chunk_to_post = json.load(f)

        print(f"Loaded story index: {len(self.posts)} stories, {len(self.chunk_to_post)} chunks")
        return True

    def _load_episode_index(self, path=EPISODE_INDEX_PATH):
        data_path = f"{path}_data.json"

        if FAISS_AVAILABLE:
            idx_path = f"{path}.idx"
            if not (os.path.exists(idx_path) and os.path.exists(data_path)):
                return False
            self.episode_index = faiss.read_index(idx_path)
        else:
            npy_path = f"{path}.npy"
            if not (os.path.exists(npy_path) and os.path.exists(data_path)):
                return False
            self.episode_index = np.load(npy_path)

        with open(data_path, "r", encoding="utf-8") as f:
            self.episodes_data = json.load(f)

        chunks_path = f"{path}_chunks.json"
        if os.path.exists(chunks_path):
            with open(chunks_path, "r", encoding="utf-8") as f:
                self.ep_chunk_to_episode = json.load(f)
        else:
            self.ep_chunk_to_episode = list(range(len(self.episodes_data)))

        print(f"Loaded episode index: {len(self.episodes_data)} episodes")
        return True
