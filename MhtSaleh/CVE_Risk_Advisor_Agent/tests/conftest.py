from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def isolated_runtime(tmp_path, monkeypatch):
    from app import monitoring
    from app.tools import cache

    monkeypatch.setenv("CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(monitoring, "LOG_PATH", tmp_path / "logs" / "requests.jsonl")
    cache._MEMORY_CACHE.clear()
    yield
    cache._MEMORY_CACHE.clear()
