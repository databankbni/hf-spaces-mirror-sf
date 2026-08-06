"""
Incrementally update tftc_posts.json and the FAISS story index with new
r/TalesFromTheCreeps posts, then optionally trim to the N most recent posts
(writing evicted posts to cache/overflow_posts.json) and/or merge in an
overflow file handed off from another space.
"""
import json, time, datetime, requests, os
import numpy as np

HEADERS = {"User-Agent": "CreepcastStoryFinder/1.0", "Accept": "application/json"}
URL = "https://arctic-shift.photon-reddit.com/api/posts/search"
CACHE = "cache"


def clean_post(p):
    selftext = (p.get("selftext") or "").strip()
    EXCLUDED = {"Need Help","Offering Help","Writing Help","Story Shoutout",
                "Fan Story Discussion","Mod Announcement","Publishing Announcement",
                "Prompt (MOD APPROVED)"}
    if len(selftext) < 500 or selftext in ("[removed]", "[deleted]"):
        return None
    if (p.get("link_flair_text") or "").strip() in EXCLUDED:
        return None
    permalink = p.get("permalink", "")
    return {
        "id": p.get("id", ""),
        "title": p.get("title", ""),
        "selftext": selftext[:4000],
        "score": p.get("score", 0),
        "url": f"https://www.reddit.com{permalink}",
        "flair": (p.get("link_flair_text") or ""),
        "created_utc": p.get("created_utc", 0),
        "num_comments": p.get("num_comments", 0),
        "author": p.get("author", ""),
        "subreddit": "TalesFromTheCreeps",
    }


def fetch_older(before_ts, existing_ids):
    """Fetch posts older than before_ts."""
    print(f"\nFetching older posts (before {datetime.datetime.fromtimestamp(before_ts)})...")
    new_posts = []
    before = before_ts
    page = 0
    while True:
        try:
            resp = requests.get(URL, params={
                "subreddit": "TalesFromTheCreeps", "limit": 100,
                "sort": "desc", "before": before
            }, headers=HEADERS, timeout=20)
            posts = resp.json().get("data") or []
        except Exception as e:
            print(f"  Error on page {page}: {e}")
            break
        if not posts:
            print("  Reached end of archive")
            break
        for p in posts:
            if p.get("id") in existing_ids:
                continue
            cleaned = clean_post(p)
            if cleaned:
                new_posts.append(cleaned)
                existing_ids.add(p["id"])
        before = posts[-1]["created_utc"]
        page += 1
        if page % 5 == 0:
            print(f"  Page {page}: {len(new_posts)} new older posts so far…")
        time.sleep(0.3)
    print(f"  Found {len(new_posts)} new older posts")
    return new_posts


def fetch_newer(after_ts, existing_ids):
    """Fetch all posts newer than after_ts, paginating until we reach the cutoff."""
    print(f"\nFetching newer posts (after {datetime.datetime.fromtimestamp(after_ts)})...")
    new_posts = []
    before = None
    page = 0
    while True:
        params = {"subreddit": "TalesFromTheCreeps", "limit": 100, "sort": "desc"}
        if before:
            params["before"] = before
        try:
            resp = requests.get(URL, params=params, headers=HEADERS, timeout=20)
            posts = resp.json().get("data") or []
        except Exception as e:
            print(f"  Error on page {page}: {e}")
            break
        if not posts:
            break
        reached_cutoff = False
        for p in posts:
            if p.get("created_utc", 0) <= after_ts:
                reached_cutoff = True
                break
            if p.get("id") in existing_ids:
                continue
            cleaned = clean_post(p)
            if cleaned:
                new_posts.append(cleaned)
                existing_ids.add(p["id"])
        if reached_cutoff:
            break
        before = posts[-1]["created_utc"]
        page += 1
        time.sleep(0.3)
    print(f"  Found {len(new_posts)} new recent posts")
    return new_posts


def load_rag_with_new_posts(new_posts):
    """Load the existing FAISS index and embed+append any new posts (in-memory, not saved)."""
    from rag_engine import CreepcastRAG

    print(f"\nLoading existing FAISS index...")
    rag = CreepcastRAG()
    rag.load_index()
    print(f"  Loaded: {len(rag.posts)} posts, {len(rag.chunk_to_post)} chunks")

    if new_posts:
        all_new_texts = []
        new_chunk_to_post = []
        base_idx = len(rag.posts)
        for i, post in enumerate(new_posts):
            for chunk in rag._chunk_story(post):
                all_new_texts.append(chunk)
                new_chunk_to_post.append(base_idx + i)

        print(f"  Embedding {len(all_new_texts)} new chunks from {len(new_posts)} new posts...")
        new_embeddings = rag._encode_passages(all_new_texts).astype(np.float32)
        rag.story_index.add(new_embeddings)
        rag.posts.extend(new_posts)
        rag.chunk_to_post.extend(new_chunk_to_post)
        print(f"  Index now: {len(rag.posts)} posts, {len(rag.chunk_to_post)} chunks")

    return rag


def trim_to_recent(rag, keep_count):
    """
    Keep only the keep_count most-recent posts (by created_utc) in rag's
    index, rebuilt from the existing embeddings (no re-embedding needed).
    Returns the list of evicted (overflow) posts.
    """
    import faiss

    if len(rag.posts) <= keep_count:
        return []

    order = sorted(range(len(rag.posts)), key=lambda i: rag.posts[i]["created_utc"])
    keep_idx_set = set(order[-keep_count:])
    overflow_posts = [rag.posts[i] for i in range(len(rag.posts)) if i not in keep_idx_set]

    old_to_new = {}
    new_posts_list = []
    for i in range(len(rag.posts)):
        if i in keep_idx_set:
            old_to_new[i] = len(new_posts_list)
            new_posts_list.append(rag.posts[i])

    keep_chunk_indices = []
    new_chunk_to_post = []
    for chunk_i, post_i in enumerate(rag.chunk_to_post):
        if post_i in keep_idx_set:
            keep_chunk_indices.append(chunk_i)
            new_chunk_to_post.append(old_to_new[post_i])

    embeddings = np.zeros((len(keep_chunk_indices), rag.dim), dtype=np.float32)
    for new_i, old_chunk_i in enumerate(keep_chunk_indices):
        embeddings[new_i] = rag.story_index.reconstruct(old_chunk_i)

    new_index = faiss.IndexFlatIP(rag.dim)
    new_index.add(embeddings)

    rag.posts = new_posts_list
    rag.chunk_to_post = new_chunk_to_post
    rag.story_index = new_index
    return overflow_posts


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=None,
                        help="If set, keep only the N most recent posts in the index; "
                             "evicted posts are written to cache/overflow_posts.json")
    parser.add_argument("--skip-older", action="store_true",
                        help="Don't fetch posts older than the current cache "
                             "(use for a recent-only space, so it doesn't re-absorb archive history)")
    parser.add_argument("--skip-newer", action="store_true",
                        help="Don't fetch posts newer than the current cache "
                             "(use for an archive-only space, so it doesn't duplicate the recent space)")
    parser.add_argument("--merge-file", type=str, default=None,
                        help="Path to a posts JSON file (e.g. overflow handed off from another space) "
                             "to merge into this index")
    args = parser.parse_args()

    with open(os.path.join(CACHE, "tftc_posts.json")) as f:
        existing = json.load(f)

    existing_ids = {p["id"] for p in existing}
    oldest_ts = min(p["created_utc"] for p in existing)
    newest_ts = max(p["created_utc"] for p in existing)

    print(f"Existing: {len(existing)} posts")
    print(f"  Range: {datetime.datetime.fromtimestamp(oldest_ts)} → {datetime.datetime.fromtimestamp(newest_ts)}")

    older = [] if args.skip_older else fetch_older(oldest_ts, existing_ids)
    newer = [] if args.skip_newer else fetch_newer(newest_ts, existing_ids)

    merged_extra = []
    if args.merge_file and os.path.exists(args.merge_file):
        with open(args.merge_file) as f:
            merge_candidates = json.load(f)
        merged_extra = [p for p in merge_candidates if p["id"] not in existing_ids]
        for p in merged_extra:
            existing_ids.add(p["id"])
        print(f"\nMerging {len(merged_extra)} new posts from {args.merge_file} "
              f"({len(merge_candidates) - len(merged_extra)} already present, skipped)")

    all_new = older + newer + merged_extra
    print(f"\nTotal new posts: {len(all_new)} ({len(older)} older + {len(newer)} newer + {len(merged_extra)} merged)")

    rag = load_rag_with_new_posts(all_new)

    overflow_posts = []
    if args.count:
        overflow_posts = trim_to_recent(rag, args.count)
        if overflow_posts:
            print(f"Trimmed to {args.count} most recent posts; {len(overflow_posts)} moved to overflow_posts.json")

    rag.save_index()
    with open(os.path.join(CACHE, "tftc_posts.json"), "w", encoding="utf-8") as f:
        json.dump(rag.posts, f, ensure_ascii=False)
    print(f"Saved {len(rag.posts)} total posts to tftc_posts.json")

    overflow_path = os.path.join(CACHE, "overflow_posts.json")
    if overflow_posts:
        with open(overflow_path, "w", encoding="utf-8") as f:
            json.dump(overflow_posts, f, ensure_ascii=False)
    elif os.path.exists(overflow_path):
        os.remove(overflow_path)

    with open(os.path.join(CACHE, "last_updated.json"), "w", encoding="utf-8") as f:
        json.dump({"updated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")}, f)

    print("\nDone!")
