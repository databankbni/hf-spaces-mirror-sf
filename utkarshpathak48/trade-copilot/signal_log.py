"""Live Signal Logger — signal_log.py

Every time the scanner generates a trade card, we log:
  symbol, direction, entry, sl, tp1, tp2, confidence, timestamp

A background resolution job checks price 48h later and marks:
  outcome: 'win' (tp1 hit before sl), 'loss' (sl hit before tp1), 'pending'

This gives a REAL win rate calibrated on the actual live system —
all 4 components (structure + volume + positioning + catalyst) included.
No backtest assumptions. No synthesized candles. Ground truth.

Storage: JSON file on disk (persists across HF Space restarts if mounted,
         in-memory otherwise — still useful within a session).

Endpoints exposed via main.py:
  POST /api/log-signal        → log a new signal (called by scanner)
  GET  /api/signal-accuracy   → return win rate + recent log
  POST /api/resolve-signals   → trigger resolution check (called by scheduler or manually)
"""
from __future__ import annotations
import json, os, time, statistics
from pathlib import Path
from datetime import datetime, timezone

# ── Storage ───────────────────────────────────────────────────────────────────
# Try to persist to disk; fall back to memory if read-only filesystem
_LOG_PATH = Path(os.environ.get("SIGNAL_LOG_PATH", "/tmp/signal_log.json"))
_signals: list[dict] = []   # in-memory store

RESOLVE_AFTER_HOURS = 48    # check outcome after 48 hours
MIN_SIGNALS_FOR_RATE = 5    # need at least 5 resolved signals to show win rate


def _load():
    """Load signals from disk into memory on startup."""
    global _signals
    try:
        if _LOG_PATH.exists():
            with open(_LOG_PATH) as f:
                _signals = json.load(f)
    except Exception:
        _signals = []


def _save():
    """Persist signals to disk."""
    try:
        _LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(_LOG_PATH, "w") as f:
            json.dump(_signals, f, indent=2)
    except Exception:
        pass   # read-only filesystem — in-memory only


# Load on import
_load()


# ── Log a signal ──────────────────────────────────────────────────────────────

def log_signal(card: dict) -> dict:
    """Called every time scorer generates a card. Logs the signal for tracking.

    Only logs signals that are NOT vetoed (R/R < 1.0 vetoed cards are no-trade).
    Deduplicates: if the same symbol+direction was logged within last 4 hours,
    skip (same signal, just a refresh).

    Returns the logged entry dict.
    """
    if card.get("vetoed"):
        return {}   # don't log vetoed setups

    sym   = card.get("symbol", "")
    dir_  = card.get("direction", "")
    entry = card.get("close", 0)
    lv    = card.get("levels", {})
    sl    = lv.get("sl")
    tp1   = lv.get("tp1")
    tp2   = lv.get("tp2")
    conf  = card.get("confidence", 0)
    now   = time.time()

    if not sym or not entry or not sl or not tp1:
        return {}

    # Dedup: same symbol + direction within 4 hours
    for sig in reversed(_signals):
        if (sig["symbol"] == sym
                and sig["direction"] == dir_
                and now - sig["logged_at"] < 4 * 3600
                and sig["outcome"] == "pending"):
            return sig   # already logged

    entry_dict = {
        "id":          f"{sym}_{dir_}_{int(now)}",
        "symbol":      sym,
        "direction":   dir_,
        "entry":       entry,
        "sl":          sl,
        "tp1":         tp1,
        "tp2":         tp2,
        "confidence":  conf,
        "logged_at":   now,
        "logged_at_iso": datetime.fromtimestamp(now, tz=timezone.utc).isoformat(),
        "resolve_after": now + RESOLVE_AFTER_HOURS * 3600,
        "outcome":     "pending",   # 'win' | 'loss' | 'pending' | 'expired'
        "outcome_price": None,
        "outcome_at":  None,
        "r_achieved":  None,
    }

    _signals.append(entry_dict)
    # Keep last 500 signals max
    if len(_signals) > 500:
        _signals[:] = _signals[-500:]
    _save()
    return entry_dict


# ── Resolve outcomes ──────────────────────────────────────────────────────────

def resolve_signals(src) -> dict:
    """Check all pending signals that are past their resolve_after time.

    For each pending signal:
      - Fetch current price from exchange
      - If price >= tp1 (long) or price <= tp1 (short): mark WIN
      - If price <= sl  (long) or price >= sl  (short): mark LOSS
      - If 48h elapsed but neither TP1 nor SL reached: mark EXPIRED (neutral)

    NOTE: This is a simplified resolution — it checks current price, not
    tick-by-tick. A trade could have hit TP1 and then reversed. For full
    accuracy, we'd need tick data. This is a practical approximation.

    For improved accuracy: we also check the 48h price range (high/low) from
    the most recent candles available, to see if TP1 or SL was touched.
    """
    now = time.time()
    resolved_count = 0
    skipped = 0

    pending = [s for s in _signals if s["outcome"] == "pending"]

    for sig in pending:
        if now < sig["resolve_after"]:
            skipped += 1
            continue

        symbol    = sig["symbol"]
        direction = sig["direction"]
        entry     = sig["entry"]
        sl        = sig["sl"]
        tp1       = sig["tp1"]

        try:
            # Fetch recent 1h candles — look at high/low over last 48 bars
            # to detect if TP1 or SL was touched during the hold period
            df = src.klines(symbol, "1h")
            if df is None or len(df) < 2:
                continue

            # Use last 48 bars (48h of 1h candles)
            recent = df.tail(48)
            high48 = float(recent["high"].max())
            low48  = float(recent["low"].min())
            last_price = float(df["close"].iloc[-1])

            if direction == "long":
                tp1_hit = high48 >= tp1
                sl_hit  = low48  <= sl
            else:
                tp1_hit = low48  <= tp1
                sl_hit  = high48 >= sl

            # Win if TP1 hit. Loss if SL hit. If both — conservative: mark loss
            # (worst case, be honest)
            if tp1_hit and not sl_hit:
                outcome = "win"
            elif sl_hit:
                outcome = "loss"
            else:
                # Neither hit in 48h — expired
                outcome = "expired"

            # R-multiple achieved
            risk_r = abs(entry - sl)
            if outcome == "win":
                r_achieved = round(abs(tp1 - entry) / risk_r, 2) if risk_r > 0 else 0
            elif outcome == "loss":
                r_achieved = -1.0
            else:
                r_achieved = round((last_price - entry) / risk_r, 2) if risk_r > 0 else 0
                if direction == "short":
                    r_achieved = -r_achieved

            sig["outcome"]       = outcome
            sig["outcome_price"] = last_price
            sig["outcome_at"]    = now
            sig["outcome_at_iso"] = datetime.fromtimestamp(now, tz=timezone.utc).isoformat()
            sig["r_achieved"]    = r_achieved
            resolved_count += 1

        except Exception:
            continue

    if resolved_count > 0:
        _save()

    return {
        "resolved": resolved_count,
        "skipped_not_due": skipped,
        "total_pending": len([s for s in _signals if s["outcome"] == "pending"]),
    }


# ── Accuracy stats ────────────────────────────────────────────────────────────

def get_accuracy() -> dict:
    """Compute real win rate from resolved signals.

    Returns:
      total_logged:   all signals ever logged
      total_resolved: signals with win/loss outcome (not expired, not pending)
      win_rate:       wins / (wins + losses)  — None if < MIN_SIGNALS_FOR_RATE
      avg_r:          average R-multiple on resolved trades
      pending:        signals still waiting for resolution
      expired:        signals that timed out without hitting TP1 or SL
      recent:         last 20 signals with outcomes
      confidence_level: "low" / "medium" / "high" based on sample size
    """
    wins    = [s for s in _signals if s["outcome"] == "win"]
    losses  = [s for s in _signals if s["outcome"] == "loss"]
    pending = [s for s in _signals if s["outcome"] == "pending"]
    expired = [s for s in _signals if s["outcome"] == "expired"]
    resolved = wins + losses

    n = len(resolved)
    win_rate = round(len(wins) / n, 3) if n > 0 else None

    # Don't show win rate until we have enough data
    if n < MIN_SIGNALS_FOR_RATE:
        win_rate = None

    avg_r = None
    if resolved:
        r_vals = [s["r_achieved"] for s in resolved if s["r_achieved"] is not None]
        if r_vals:
            avg_r = round(statistics.mean(r_vals), 3)

    # Confidence in the win rate estimate
    if n >= 50:
        confidence_level = "high"
    elif n >= 20:
        confidence_level = "medium"
    elif n >= MIN_SIGNALS_FOR_RATE:
        confidence_level = "low"
    else:
        confidence_level = "insufficient"

    # Recent signals for display (last 20, newest first)
    recent = list(reversed(_signals[-20:]))

    return {
        "total_logged":   len(_signals),
        "total_resolved": n,
        "wins":           len(wins),
        "losses":         len(losses),
        "pending":        len(pending),
        "expired":        len(expired),
        "win_rate":       win_rate,
        "avg_r":          avg_r,
        "confidence_level": confidence_level,
        "min_signals_needed": max(0, MIN_SIGNALS_FOR_RATE - n),
        "recent":         recent,
        "resolve_after_hours": RESOLVE_AFTER_HOURS,
        "ts":             time.time(),
    }


def get_symbol_accuracy(symbol: str) -> dict:
    """Per-symbol accuracy — useful for checking if a specific coin has edge."""
    sym_sigs = [s for s in _signals if s["symbol"] == symbol]
    wins   = [s for s in sym_sigs if s["outcome"] == "win"]
    losses = [s for s in sym_sigs if s["outcome"] == "loss"]
    n = len(wins) + len(losses)
    return {
        "symbol":   symbol,
        "total":    len(sym_sigs),
        "resolved": n,
        "wins":     len(wins),
        "losses":   len(losses),
        "win_rate": round(len(wins) / n, 3) if n >= 3 else None,
    }
