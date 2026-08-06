#!/usr/bin/env python3
"""Upload results/ to the Hugging Face Space (UI-only leaderboard)."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

SPACE_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RESULTS = SPACE_ROOT / "results"
DEFAULT_REPO = "ziyuzhou02/TSFM-Realworld-Bench"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=os.getenv("HF_SPACE_REPO", DEFAULT_REPO))
    parser.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
    parser.add_argument(
        "--endpoint",
        default=os.getenv("HF_ENDPOINT", "https://huggingface.co"),
        help="HF API endpoint (use https://hf-mirror.com if needed)",
    )
    parser.add_argument(
        "--commit-message",
        default="Update leaderboard results from local eval",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    token = os.getenv("HF_TOKEN")
    if not token:
        print("HF_TOKEN is required (add to .env)", file=sys.stderr)
        return 1
    if not args.results.is_dir():
        print(f"Results directory not found: {args.results}", file=sys.stderr)
        return 1

    from huggingface_hub import HfApi

    api = HfApi(endpoint=args.endpoint, token=token)
    api.upload_folder(
        folder_path=str(args.results),
        path_in_repo="results",
        repo_id=args.repo,
        repo_type="space",
        commit_message=args.commit_message,
    )
    print(f"Pushed {args.results} → {args.repo} (results/)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
