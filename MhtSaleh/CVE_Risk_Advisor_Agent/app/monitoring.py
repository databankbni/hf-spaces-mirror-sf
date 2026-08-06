from __future__ import annotations

import json
import threading
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean
from typing import Any

from app.tools.mistral_llm import MistralClient


LOG_PATH = Path("logs") / "requests.jsonl"
_LOCK = threading.Lock()


def new_monitoring_id() -> str:
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S%f")
    return f"req_{timestamp}"


def log_request(record: dict[str, Any]) -> None:
    entry = {"timestamp": datetime.now(timezone.utc).isoformat(), **record}
    with _LOCK:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with LOG_PATH.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=True) + "\n")


def _read_records() -> list[dict[str, Any]]:
    if not LOG_PATH.exists():
        return []
    records: list[dict[str, Any]] = []
    with _LOCK:
        try:
            lines = LOG_PATH.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
    for line in lines:
        if not line.strip():
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return records


def monitoring_summary() -> dict[str, Any]:
    records = _read_records()
    total = len(records)
    blocked = sum(1 for record in records if record.get("blocked"))
    failed = sum(1 for record in records if record.get("status") == "error")
    latencies = [record.get("latency_ms", 0) for record in records]
    tool_counter: Counter[str] = Counter()
    for record in records:
        for tool in record.get("tools_used", []) or []:
            tool_counter[str(tool)] += 1
    mistral = MistralClient()

    return {
        "total_requests": total,
        "blocked_requests": blocked,
        "failed_requests": failed,
        "average_latency_ms": round(mean(latencies), 2) if latencies else 0,
        "tool_usage_counts": dict(tool_counter),
        "mistral_enabled": mistral.is_enabled(),
        "mistral_model": mistral.model,
        "recent_requests": records[-10:],
    }
