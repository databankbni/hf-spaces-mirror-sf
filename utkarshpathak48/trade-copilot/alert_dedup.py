"""Alert deduplication — prevents spamming the same signal repeatedly.

Cooldown: 4 hours per (symbol, direction) pair.
Storage: /data/alert_log.json (HuggingFace persistent volume).
Fallback: /tmp/alert_log.json if /data is not writable.
"""
from __future__ import annotations
import json
import time
import os
import logging
from pathlib import Path

logger = logging.getLogger("alert_dedup")

COOLDOWN_SECONDS = 4 * 3600  # 4 hours

# Try /data first (HF persistent volume), fall back to /tmp
def _log_path() -> Path:
    for base in ["/data", "/tmp"]:
        p = Path(base)
        if p.exists() and os.access(base, os.W_OK):
            return p / "alert_log.json"
    return Path("/tmp/alert_log.json")


class AlertDedup:
    """Thread-safe (single-process) alert deduplication with file persistence."""

    def __init__(self):
        self._path = _log_path()
        self._log: dict = self._load()

    # ── persistence ────────────────────────────────────────────────────────

    def _load(self) -> dict:
        try:
            if self._path.exists():
                with open(self._path) as f:
                    return json.load(f)
        except Exception as e:
            logger.warning("alert_dedup: could not load log: %s", e)
        return {}

    def _save(self):
        try:
            with open(self._path, "w") as f:
                json.dump(self._log, f)
        except Exception as e:
            logger.warning("alert_dedup: could not save log: %s", e)

    # ── public API ─────────────────────────────────────────────────────────

    def should_alert(self, symbol: str, direction: str) -> bool:
        """Return True if enough time has passed since the last alert."""
        key = f"{symbol}_{direction.upper()}"
        entry = self._log.get(key)
        if entry is None:
            return True
        elapsed = time.time() - entry.get("last_alert_ts", 0)
        return elapsed >= COOLDOWN_SECONDS

    def record(self, symbol: str, direction: str, confidence: float, price: float):
        """Record that an alert was just sent."""
        key = f"{symbol}_{direction.upper()}"
        existing = self._log.get(key, {})
        self._log[key] = {
            "last_alert_ts": time.time(),
            "last_alert_price": price,
            "confidence": confidence,
            "alert_count": existing.get("alert_count", 0) + 1,
        }
        self._save()

    def cooldown_remaining(self, symbol: str, direction: str) -> float:
        """Return seconds remaining in cooldown (0 if ready to alert)."""
        key = f"{symbol}_{direction.upper()}"
        entry = self._log.get(key)
        if entry is None:
            return 0.0
        elapsed = time.time() - entry.get("last_alert_ts", 0)
        return max(0.0, COOLDOWN_SECONDS - elapsed)
