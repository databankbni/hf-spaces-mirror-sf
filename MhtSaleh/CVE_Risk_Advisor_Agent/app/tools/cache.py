from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from pathlib import Path
from typing import Any


DEFAULT_TTL_SECONDS = 6 * 60 * 60
_LOCK = threading.Lock()
_MEMORY_CACHE: dict[str, dict[str, Any]] = {}


def _cache_dir() -> Path:
    root = Path(os.getenv("CACHE_DIR", ".cache"))
    root.mkdir(parents=True, exist_ok=True)
    return root


def build_cache_key(tool_name: str, params: dict[str, Any]) -> str:
    normalized = json.dumps({"tool": tool_name, "params": params}, sort_keys=True, default=str)
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    return f"{tool_name}_{digest}"


def _cache_path(key: str) -> Path:
    safe_key = "".join(char if char.isalnum() or char in {"_", "-"} else "_" for char in key)
    return _cache_dir() / f"{safe_key}.json"


def get_cache(key: str, ttl_seconds: int = DEFAULT_TTL_SECONDS) -> Any | None:
    now = time.time()
    with _LOCK:
        item = _MEMORY_CACHE.get(key)
        if item and now - float(item.get("created_at", 0)) <= ttl_seconds:
            return item.get("value")

    path = _cache_path(key)
    if not path.exists():
        return None

    try:
        item = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None

    if now - float(item.get("created_at", 0)) > ttl_seconds:
        return None

    with _LOCK:
        _MEMORY_CACHE[key] = item
    return item.get("value")


def set_cache(key: str, value: Any) -> None:
    item = {"created_at": time.time(), "value": value}
    with _LOCK:
        _MEMORY_CACHE[key] = item

    try:
        _cache_path(key).write_text(json.dumps(item, ensure_ascii=True, indent=2), encoding="utf-8")
    except OSError:
        # Cache failures should never break the agent.
        return

