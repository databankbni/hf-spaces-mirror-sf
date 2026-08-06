#!/usr/bin/env python3
"""
Tavily AI Search - Optimized search for LLMs and AI applications.
No external dependencies required (uses stdlib only).
"""

import argparse
import json
import os
import sys
import urllib.request
import urllib.error
from typing import Optional, List


def get_api_key() -> Optional[str]:
    key = os.environ.get("TAVILY_API_KEY")
    if key:
        return key
    env_path = os.path.expanduser("~/.openclaw/.env")
    if os.path.isfile(env_path):
        with open(env_path) as f:
            for line in f:
                line = line.strip()
                if line.startswith("TAVILY_API_KEY="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    return None


def search(
    query: str,
    api_key: str = None,
    search_depth: str = "basic",
    topic: str = "general",
    max_results: int = 5,
    include_answer: bool = True,
    include_raw_content: bool = False,
    include_images: bool = False,
    include_domains: Optional[List[str]] = None,
    exclude_domains: Optional[List[str]] = None,
) -> dict:
    api_key = api_key or get_api_key()
    if not api_key:
        return {"error": "Tavily API key required", "setup": "Set TAVILY_API_KEY env var or --api-key"}

    payload = {
        "api_key": api_key,
        "query": query,
        "search_depth": search_depth,
        "topic": topic,
        "max_results": max_results,
        "include_answer": include_answer,
        "include_raw_content": include_raw_content,
        "include_images": include_images,
    }
    if include_domains:
        payload["include_domains"] = include_domains
    if exclude_domains:
        payload["exclude_domains"] = exclude_domains

    try:
        req = urllib.request.Request(
            "https://api.tavily.com/search",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return {
            "success": True, "query": query,
            "answer": data.get("answer"), "results": data.get("results", []),
            "images": data.get("images", []),
        }
    except Exception as e:
        return {"error": str(e)}


def main():
    p = argparse.ArgumentParser(description="Tavily AI Search for LLMs")
    p.add_argument("query")
    p.add_argument("--api-key")
    p.add_argument("--depth", choices=["basic", "advanced"], default="basic")
    p.add_argument("--topic", choices=["general", "news"], default="general")
    p.add_argument("--max-results", type=int, default=5)
    p.add_argument("--no-answer", action="store_true")
    p.add_argument("--raw-content", action="store_true")
    p.add_argument("--images", action="store_true")
    p.add_argument("--include-domains", nargs="+")
    p.add_argument("--exclude-domains", nargs="+")
    p.add_argument("--json", action="store_true")
    args = p.parse_args()

    r = search(args.query, api_key=args.api_key, search_depth=args.depth, topic=args.topic,
               max_results=args.max_results, include_answer=not args.no_answer,
               include_raw_content=args.raw_content, include_images=args.images,
               include_domains=args.include_domains, exclude_domains=args.exclude_domains)

    if args.json:
        print(json.dumps(r, indent=2, ensure_ascii=False))
        return

    if "error" in r:
        print(f"Error: {r['error']}", file=sys.stderr)
        sys.exit(1)

    if r.get("answer"):
        print(f"=== AI ANSWER ===\n{r['answer']}\n")
    if r.get("results"):
        for i, item in enumerate(r["results"], 1):
            print(f"{i}. {item.get('title','')}  ({item.get('url','')})")
            if item.get("content"):
                c = item["content"][:200]
                print(f"   {c}")


if __name__ == "__main__":
    main()
