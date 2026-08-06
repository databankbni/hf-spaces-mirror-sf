"""
Data collection — no API credentials required.

Sources:
  Episodes  → Megaphone podcast RSS feed (feeds.megaphone.fm/creepcast)
  Stories   → r/TalesFromTheCreeps via Arctic Shift public archive API
  [optional]→ Reddit via PRAW (requires REDDIT_CLIENT_ID + SECRET)
"""

import os
import json
import time
import re
import warnings
import requests
from bs4 import BeautifulSoup

try:
    from bs4 import XMLParsedAsHTMLWarning
    warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)
except ImportError:
    pass

try:
    import praw
    PRAW_AVAILABLE = True
except ImportError:
    PRAW_AVAILABLE = False

CACHE_DIR = "cache"
os.makedirs(CACHE_DIR, exist_ok=True)

HEADERS = {
    "User-Agent": "CreepcastStoryFinder/1.0 (educational; reddit.com/u/DrCreepyData)",
    "Accept": "application/json",
}

PODCAST_RSS_URL = "https://feeds.megaphone.fm/creepcast"
ARCTIC_SHIFT_URL = "https://arctic-shift.photon-reddit.com/api/posts/search"
ARCTIC_SHIFT_IDS_URL = "https://arctic-shift.photon-reddit.com/api/posts/ids"

# Episodes whose source stories come from subreddits other than r/TalesFromTheCreeps.
# Maps a substring of the episode title (lowercase) → list of Reddit post IDs to fetch.
NOSLEEP_EPISODE_SOURCES: dict[str, list[str]] = {
    "my property isn't normal": ["8j9y4o", "8jo10u", "8khkip"],
    "moon is on fire": ["2tsl9q", "2u5mr1", "2ucqo0"],
}


# ---------------------------------------------------------------------------
# Episode data — Megaphone podcast RSS
# ---------------------------------------------------------------------------

def fetch_creepcast_podcast_rss():
    print("Fetching CreepCast podcast RSS…")
    try:
        resp = requests.get(PODCAST_RSS_URL, headers=HEADERS, timeout=30)
        resp.raise_for_status()
    except Exception as e:
        print(f"  Warning: podcast RSS fetch failed: {e}")
        return []

    soup = BeautifulSoup(resp.content, "html.parser")
    items = soup.find_all("item")
    episodes = []
    for i, item in enumerate(items):
        title_el = item.find("title")
        desc_el = item.find("description")
        pub_el = item.find("pubdate")

        raw_title = title_el.text.strip() if title_el else ""
        clean_title = re.sub(r"\s*\|\s*CreepCast$", "", raw_title).strip()

        desc_html = desc_el.text if desc_el else ""
        desc_text = BeautifulSoup(desc_html, "html.parser").get_text(" ", strip=True)
        desc_text = re.sub(r"Learn more about your ad choices.*", "", desc_text).strip()

        episodes.append({
            "number": str(len(items) - i),
            "title": clean_title,
            "stories": "",
            "story_titles": [],
            "date": pub_el.text.strip() if pub_el else "",
            "description": desc_text,
        })

    print(f"Fetched {len(episodes)} podcast episodes")
    return episodes


def scrape_creepcast_wiki():
    return fetch_creepcast_podcast_rss()


# ---------------------------------------------------------------------------
# Story data — r/TalesFromTheCreeps via Arctic Shift archive
# ---------------------------------------------------------------------------

def fetch_tftc_posts(max_posts=5000):
    """
    Fetch r/TalesFromTheCreeps posts from the Arctic Shift public archive API.
    No authentication required. Paginates backward through all posts.
    """
    print(f"Fetching r/TalesFromTheCreeps posts from Arctic Shift (up to {max_posts})…")
    stories = []
    before = None
    page = 0

    while len(stories) < max_posts:
        params = {"subreddit": "TalesFromTheCreeps", "limit": 100, "sort": "desc"}
        if before:
            params["before"] = before

        try:
            resp = requests.get(ARCTIC_SHIFT_URL, params=params, headers=HEADERS, timeout=20)
            resp.raise_for_status()
            posts = resp.json().get("data") or []
        except Exception as e:
            print(f"  Warning: fetch failed on page {page}: {e}")
            break

        if not posts:
            print("  No more posts — reached end of archive")
            break

        for p in posts:
            selftext = (p.get("selftext") or "").strip()
            if len(selftext) < 300 or selftext in ("[removed]", "[deleted]"):
                continue
            permalink = p.get("permalink", "")
            stories.append({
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
            })

        before = posts[-1]["created_utc"]
        page += 1
        if page % 10 == 0:
            print(f"  Page {page}: {len(stories)} stories so far…")
        time.sleep(0.3)

    print(f"Fetched {len(stories)} r/TalesFromTheCreeps stories")
    return stories


# ---------------------------------------------------------------------------
# Reddit via PRAW (optional — only used if credentials are set)
# ---------------------------------------------------------------------------

def has_reddit_credentials():
    return bool(os.environ.get("REDDIT_CLIENT_ID") and os.environ.get("REDDIT_CLIENT_SECRET"))


def fetch_reddit_posts(subreddit_name, limit=1000, sort="top"):
    """Fetch posts using PRAW (requires REDDIT_CLIENT_ID + REDDIT_CLIENT_SECRET)."""
    if not has_reddit_credentials():
        raise EnvironmentError("Reddit credentials not set.")
    if not PRAW_AVAILABLE:
        raise ImportError("praw not installed — run: pip install praw")

    reddit = praw.Reddit(
        client_id=os.environ["REDDIT_CLIENT_ID"],
        client_secret=os.environ["REDDIT_CLIENT_SECRET"],
        user_agent="CreepcastStoryFinder/1.0 (educational)",
    )
    sub = reddit.subreddit(subreddit_name)
    sorter = {
        "top": lambda: sub.top(time_filter="all", limit=limit),
        "hot": lambda: sub.hot(limit=limit),
        "new": lambda: sub.new(limit=limit),
    }
    posts = []
    for s in sorter.get(sort, sorter["top"])():
        posts.append({
            "id": s.id,
            "title": s.title,
            "selftext": (s.selftext or "")[:4000],
            "score": s.score,
            "url": f"https://reddit.com{s.permalink}",
            "flair": s.link_flair_text or "",
            "created_utc": s.created_utc,
            "num_comments": s.num_comments,
            "author": str(s.author) if s.author else "[deleted]",
            "subreddit": subreddit_name,
        })
        time.sleep(0.05)
    print(f"Fetched {len(posts)} posts from r/{subreddit_name} via PRAW")
    return posts


def fetch_user_tftc_posts(username, limit=20):
    """Fetch a user's posts from r/TalesFromTheCreeps via Arctic Shift."""
    try:
        resp = requests.get(
            ARCTIC_SHIFT_URL,
            params={"author": username, "subreddit": "TalesFromTheCreeps", "limit": limit, "sort": "desc"},
            headers=HEADERS,
            timeout=15,
        )
        resp.raise_for_status()
        posts = resp.json().get("data") or []
        stories = []
        for p in posts:
            selftext = (p.get("selftext") or "").strip()
            if len(selftext) < 100 or selftext in ("[removed]", "[deleted]"):
                continue
            permalink = p.get("permalink", "")
            stories.append({
                "id": p.get("id", ""),
                "title": p.get("title", ""),
                "selftext": selftext,
                "url": f"https://www.reddit.com{permalink}",
                "score": p.get("score", 0),
            })
        return stories
    except Exception as e:
        print(f"Error fetching stories for u/{username}: {e}")
        return []


def fetch_posts_by_ids(post_ids: list[str]) -> list[dict]:
    """Fetch specific Reddit posts from Arctic Shift by their IDs."""
    if not post_ids:
        return []
    try:
        resp = requests.get(
            ARCTIC_SHIFT_IDS_URL,
            params={"ids": ",".join(post_ids)},
            headers=HEADERS,
            timeout=20,
        )
        resp.raise_for_status()
        return resp.json().get("data") or []
    except Exception as e:
        print(f"  Warning: fetch_posts_by_ids failed: {e}")
        return []


def enrich_episodes_with_story_text(episodes, posts):
    """
    Match each episode to r/TalesFromTheCreeps stories using title + quoted phrases.
    Attaches full story text so the episode index can match on content, not just RSS blurbs.
    """
    STOP = {
        'a', 'an', 'the', 'and', 'or', 'of', 'in', 'to', 'with', 'from', 'for',
        'is', 'it', 'my', 'on', 'at', 'by', 'as', 'i', 'was', 'we', 'they',
        'that', 'this', 'be', 'are', 'were', 'been', 'about', 'up', 'out', 'but',
        'not', 'so', 'if', 'do', 'did', 'had', 'have', 'has', 'will', 'can', 'just',
        'also', 'into', 'its', 'their', 'our', 'he', 'she', 'who', 'what', 'when',
        'where', 'how', 'all', 'two', 'one', 'no', 'new', 'get', 'more',
    }

    def keywords(text):
        words = re.sub(r"[^\w\s]", "", text.lower()).split()
        return set(w for w in words if w not in STOP and len(w) > 2)

    # Precompute keyword sets for all post titles
    post_kw = [(keywords(p.get("title", "")), p) for p in posts]

    # Pre-fetch nosleep source stories so we can inject them below
    _nosleep_cache: dict[str, list[dict]] = {}
    for key, ids in NOSLEEP_EPISODE_SOURCES.items():
        fetched = fetch_posts_by_ids(ids)
        if fetched:
            _nosleep_cache[key] = fetched
            print(f"  Fetched {len(fetched)} nosleep source posts for '{key}'")

    enriched = 0
    for ep in episodes:
        query_sources = []

        ep_title = ep.get("title", "")

        # Check for manually-specified nosleep source stories first
        ep_title_lower = ep_title.lower()
        for key, source_posts in _nosleep_cache.items():
            if key in ep_title_lower:
                combined = " ".join(
                    f"{p.get('title', '')} {(p.get('selftext') or '')}"
                    for p in source_posts
                )
                ep["source_story_text"] = combined
                ep["matched_story_titles"] = [p.get("title", "") for p in source_posts]
                ep["story_texts"] = combined[:6000]
                enriched += 1
                break

        if ep_title:
            query_sources.append(ep_title)

        # Quoted story names inside the RSS description
        desc = ep.get("description", "")
        quoted = re.findall(r"['‘’\"“”]([^'\"]{10,80})['‘’\"“”]", desc)
        query_sources.extend(quoted)

        best: dict[str, float] = {}
        for source in query_sources:
            src_kw = keywords(source)
            if len(src_kw) < 2:
                continue
            for post_kw_set, post in post_kw:
                overlap = len(src_kw & post_kw_set)
                frac = overlap / max(len(src_kw), 1)
                if frac >= 0.5 and overlap >= 2:
                    pid = post.get("id", "")
                    best[pid] = max(best.get(pid, 0.0), frac)

        if best and not ep.get("source_story_text"):
            top_ids = sorted(best, key=best.__getitem__, reverse=True)[:3]
            id_set = set(top_ids)
            top_posts = [p for _, p in post_kw if p.get("id") in id_set]

            ep["story_texts"] = " ".join(
                f"{p.get('title', '')} {(p.get('selftext') or '')[:2000]}"
                for p in top_posts
            )
            ep["matched_story_titles"] = [p.get("title", "") for p in top_posts]
            enriched += 1

    print(f"Enriched {enriched}/{len(episodes)} episodes with story text from r/TalesFromTheCreeps")
    return episodes


def fetch_subreddit_posts(subreddit_name="TalesFromTheCreeps", limit=5000, sort="top"):
    """
    Fetch stories. Uses PRAW if credentials are set, otherwise Arctic Shift.
    """
    if has_reddit_credentials():
        return fetch_reddit_posts(subreddit_name, limit, sort)
    return fetch_tftc_posts(max_posts=limit)


# ---------------------------------------------------------------------------
# Caching helper
# ---------------------------------------------------------------------------

def load_or_fetch(cache_file, fetch_fn, *args, force_refresh=False, **kwargs):
    """Return cached JSON if available; otherwise fetch, cache, and return."""
    cache_path = os.path.join(CACHE_DIR, cache_file)

    if os.path.exists(cache_path) and not force_refresh:
        print(f"Loading from cache: {cache_path}")
        with open(cache_path, "r", encoding="utf-8") as f:
            return json.load(f)

    print(f"Fetching fresh data for {cache_file}…")
    data = fetch_fn(*args, **kwargs)

    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    return data


def has_cached_posts():
    return os.path.exists(os.path.join(CACHE_DIR, "tftc_posts.json"))
