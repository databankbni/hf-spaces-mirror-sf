"""Scoring engine — 35/20/15/15/15 framework (with Price Action).

Every input is a computed number from exchange.py + indicators.py.
The LLM-style narrative is template-filled from those numbers — no hallucination.

Weight breakdown:
  35% Structure    — EMA alignment, trend, S/R position
  20% Volume       — volume confirmation across TFs
  15% Positioning  — funding rate + OI
  15% Catalyst     — Fear & Greed + news sentiment
  15% Price Action — candlestick + chart patterns + order blocks + confluence

PA is loaded lazily — if patterns.py / chart_patterns.py / order_blocks.py /
confluence.py are missing, falls back to 40/20/20/20 (old formula).
"""
from __future__ import annotations
import math, statistics, os
import pandas as pd
from indicators import analyze_timeframe
from exchange import pick_source, INTERVAL_MS
from catalyst import score_catalyst as _catalyst_score
import time

# ── Strategy Fix Plan config (F2a, F3a) — additive, no scoring-engine change ──
# TP_DYN_R: dynamic-TP distance in R multiples, evidence zone 0.5-0.8R (default 0.7).
TP_DYN_R = float(os.environ.get("TP_DYN_R", "0.7"))


def _roc_pct(df, n: int) -> float | None:
    """% change from the closed candle n bars back to the latest closed candle.

    Used for entry-momentum readout (Strategy Fix Plan F2a) — no extra API calls,
    reuses the already-fetched 5m/15m raw OHLCV DataFrames.
    """
    if df is None or len(df) < n + 1:
        return None
    try:
        prev = float(df["close"].iloc[-1 - n])
        cur = float(df["close"].iloc[-1])
        if prev == 0:
            return None
        return round((cur - prev) / prev * 100, 4)
    except Exception:
        return None

# Markov + HMM — imported lazily to avoid startup errors if not yet installed
try:
    from markov import analyze_symbol as _markov_analyze
    from hmm import hmm_analyze as _hmm_analyze
    _MARKOV_AVAILABLE = True
except ImportError:
    _MARKOV_AVAILABLE = False

# Backtest — imported lazily; results cached 6h in backtest.py
try:
    from backtest import backtest_symbol as _backtest_symbol
    _BT_AVAILABLE = True
except ImportError:
    _BT_AVAILABLE = False

# Price Action modules — imported lazily; all 4 must succeed together
try:
    from patterns import detect_patterns, pattern_score, pattern_signal
    from chart_patterns import detect_chart_patterns, chart_pattern_score
    from order_blocks import detect_order_blocks, ob_fvg_score
    from confluence import analyze_confluence
    _PA_AVAILABLE = True
except ImportError:
    _PA_AVAILABLE = False

# Minimum trades required to trust backtest win rate
BT_MIN_TRADES = 10
BT_BLEND_WEIGHT = 0.70   # 70% backtest, 30% heuristic when N >= BT_MIN_TRADES


TIMEFRAMES = ["1h", "15m", "5m"]
KLINE_LIMIT = 500


def _fetch_klines(src, symbol, interval):
    df = src.klines(symbol, interval)
    return df


def compute_taker_ratio(df: pd.DataFrame, lookback: int = 10) -> float | None:
    """Compute taker buy ratio over the last `lookback` closed candles.

    Formula:
        ratio = sum(taker_buy_vol[-lookback:]) / sum(volume[-lookback:])

    Returns a float in [0.0, 1.0], or None if:
      - the DataFrame has no 'taker_buy_vol' column
      - all values in the window are NaN (exchange didn't provide taker data)
      - total volume in the window is zero
      - fewer than lookback closed candles available

    Interpretation:
      > 0.55  — buyers are aggressive (bullish order flow)
      < 0.45  — sellers are aggressive (bearish order flow)
      0.45–0.55 — neutral
    """
    if df is None or df.empty:
        return None
    if "taker_buy_vol" not in df.columns:
        return None

    # Use last `lookback` CLOSED candles (caller must have already stripped live bar)
    window = df.tail(lookback)
    if len(window) < 3:
        return None  # too few candles — signal is meaningless

    tbv = pd.to_numeric(window["taker_buy_vol"], errors="coerce")
    vol = pd.to_numeric(window["volume"],         errors="coerce")

    # If every taker value is NaN the exchange didn't supply it
    if tbv.isna().all():
        return None

    total_vol = vol.sum(skipna=True)
    if total_vol <= 0:
        return None

    total_tbv = tbv.sum(skipna=True)
    ratio = total_tbv / total_vol
    # Clamp to [0, 1] defensively — malformed data should never escape
    return round(float(max(0.0, min(1.0, ratio))), 4)


def _score_structure(tf_data: dict) -> tuple[float, list[str]]:
    """40% weight: trend + S/R position + EMA alignment."""
    notes = []
    score = 0.0
    h = tf_data.get("1h", {})
    m15 = tf_data.get("15m", {})
    if "error" in h or "error" in m15:
        return 0.0, ["insufficient data"]

    struct_1h = h.get("structure", "range")
    struct_15m = m15.get("structure", "range")
    if struct_1h == struct_15m == "uptrend":
        score += 40; notes.append("HTF + LTF uptrend aligned")
    elif struct_1h == struct_15m == "downtrend":
        score += 40; notes.append("HTF + LTF downtrend aligned")
    elif struct_1h == struct_15m:
        score += 20; notes.append("Timeframes aligned: range")
    else:
        score += 10; notes.append(f"Mixed structure: {struct_1h}/{struct_15m}")

    close = m15.get("close", 0)
    sup = m15.get("support"); res = m15.get("resistance")
    if sup and res and res > sup:
        rr_to_res = (res - close) / (close - sup + 1e-12)
        if rr_to_res >= 2.0:
            score = min(score + 5, 40)
            notes.append(f"Good R/R to resistance ({rr_to_res:.1f}x)")
        elif rr_to_res < 0.5:
            score = max(score - 10, 0)
            notes.append("Close to resistance — tight room")

    return round(score / 40, 3), notes  # normalize to 0–1


def _score_volume(tf_data: dict) -> tuple[float, list[str]]:
    """20% weight: volume confirmation across timeframes."""
    notes = []
    ratios = []
    for tf in ("1h", "15m"):
        vr = tf_data.get(tf, {}).get("vol_ratio")
        if vr is not None:
            ratios.append(vr)
    if not ratios:
        return 0.5, ["no volume data"]
    avg_ratio = statistics.mean(ratios)
    if avg_ratio >= 1.5:
        score = 1.0; notes.append(f"Strong volume ({avg_ratio:.1f}x avg)")
    elif avg_ratio >= 1.0:
        score = 0.7; notes.append(f"Normal volume ({avg_ratio:.1f}x avg)")
    elif avg_ratio >= 0.7:
        score = 0.4; notes.append(f"Below-avg volume ({avg_ratio:.1f}x avg) — caution")
    else:
        score = 0.1; notes.append(f"Weak volume ({avg_ratio:.1f}x avg) — avoid")
    return score, notes


def _score_positioning(funding_primary: float | None, oi_primary: float | None,
                        funding_secondary: float | None = None,
                        oi_secondary: float | None = None,
                        taker_ratio: float | None = None,
                        direction: str = "long") -> tuple[float, list[str]]:
    """20% weight: funding rate + OI cross-validated across BingX + Binance + taker buy/sell ratio."""
    notes = []
    # Prefer primary (BingX); supplement with secondary (Binance) if primary missing
    funding_rate = funding_primary if funding_primary is not None else funding_secondary
    oi = oi_primary if oi_primary is not None else oi_secondary

    if funding_rate is None and oi is None:
        return 0.5, ["no positioning data available"]

    score = 0.5
    funding_crowded_long = False  # track for taker conflict detection
    if funding_rate is not None:
        fr_pct = funding_rate * 100
        if abs(fr_pct) < 0.01:
            notes.append(f"Funding neutral ({fr_pct:.4f}%)")
        elif fr_pct > 0.05:
            score -= 0.2; notes.append(f"Funding high positive ({fr_pct:.4f}%) — longs crowded")
            funding_crowded_long = True
        elif fr_pct < -0.05:
            score += 0.2; notes.append(f"Funding negative ({fr_pct:.4f}%) — squeeze potential")
        else:
            notes.append(f"Funding mild ({fr_pct:.4f}%)")

    # Cross-validate: flag if BingX and Binance funding diverge
    if funding_primary is not None and funding_secondary is not None:
        diverge = abs(funding_primary - funding_secondary) * 100
        if diverge > 0.02:
            notes.append(f"⚠ Funding divergence: BingX {funding_primary*100:.4f}% vs Binance {funding_secondary*100:.4f}%")
            score -= 0.1  # penalise uncertainty

    # Cross-validate volume/OI: if Binance OI available alongside BingX, use average
    if oi_primary is not None and oi_secondary is not None:
        notes.append(f"OI cross-validated (BingX+Binance)")
    elif oi_secondary is not None and oi_primary is None:
        notes.append(f"OI from Binance (BingX not available)")

    # ── Taker buy/sell ratio signal ───────────────────────────────────────
    # Computed from last 15m kline: takerBuyBaseAssetVolume / volume
    # >0.55 = buyers aggressive (bullish), <0.45 = sellers aggressive (bearish)
    if taker_ratio is not None:
        if taker_ratio > 0.55 and direction == "long":
            score += 0.15
            notes.append(f"Taker buy ratio {taker_ratio:.2f} — buyer aggression confirms long")
            if funding_crowded_long:
                notes.append("⚠ Funding crowded but buyers still aggressive — mixed signal")
        elif taker_ratio < 0.45 and direction == "short":
            score += 0.15
            notes.append(f"Taker sell ratio {taker_ratio:.2f} — seller aggression confirms short")
        elif taker_ratio > 0.55 and direction == "short":
            score -= 0.10
            notes.append(f"Taker buy ratio {taker_ratio:.2f} — buyer aggression counter to short")
        elif taker_ratio < 0.45 and direction == "long":
            score -= 0.10
            notes.append(f"Taker sell ratio {taker_ratio:.2f} — seller aggression counter to long")
        else:
            notes.append(f"Taker ratio neutral ({taker_ratio:.2f})")

    score = max(0.0, min(1.0, score))
    return round(score, 3), notes


def _score_catalyst(symbol: str) -> tuple[float, list[str]]:
    """20% weight: Fear & Greed Index + CryptoPanic per-coin news sentiment."""
    try:
        score, notes, _raw = _catalyst_score(symbol)
        return score, notes
    except Exception as e:
        return 0.5, [f"catalyst error: {str(e)[:80]}"]


def _stop_target(tf_data: dict, direction: str) -> dict:
    m15 = tf_data.get("15m", {})
    close = m15.get("close", 0)
    atr = m15.get("atr14", 0)
    sup = m15.get("support")
    res = m15.get("resistance")

    if direction == "long":
        sl = round(close - 1.2 * atr, 6) if not sup else round(
            min(sup - atr * 0.3, close - 1.2 * atr), 6)
        tp1 = round(close + 1.5 * atr, 6) if not res else round(
            min(res, close + 1.5 * atr), 6)
        tp2 = round(close + 2.5 * atr, 6)
        tp3 = round(close + 4.0 * atr, 6)
    else:
        sl = round(close + 1.2 * atr, 6) if not res else round(
            max(res + atr * 0.3, close + 1.2 * atr), 6)
        tp1 = round(close - 1.5 * atr, 6) if not sup else round(
            max(sup, close - 1.5 * atr), 6)
        tp2 = round(close - 2.5 * atr, 6)
        tp3 = round(close - 4.0 * atr, 6)

    stop_dist = abs(close - sl)
    rr1 = round(abs(close - tp1) / stop_dist, 2) if stop_dist > 0 else 0
    return {"sl": sl, "tp1": tp1, "tp2": tp2, "tp3": tp3, "rr1": rr1}


def _size_suggestion(account: float, risk_pct: float, close: float, sl: float,
                     user_leverage: float = 1.0) -> dict:
    risk_usd = account * risk_pct / 100
    stop_dist = abs(close - sl)
    if stop_dist <= 0:
        return {"risk_usd": 0, "units": 0, "notional": 0, "margin_to_post": 0}
    units = risk_usd / stop_dist
    notional = units * close
    lev = max(user_leverage, 1.0)
    return {
        "risk_usd": round(risk_usd, 2),
        "units": round(units, 4),
        "notional": round(notional, 2),
        "margin_to_post": round(notional / lev, 2),
    }


def _score_probability(tf_data: dict, direction: str, levels: dict) -> tuple[float, float, list[str]]:
    """Estimate win probability and expected value for a trade setup.

    P(win) is built from three independent signals, each contributing equally:
      1. RSI zone edge   — is RSI in an extreme zone that favours mean reversion / continuation?
      2. Structure align — are both 1h + 15m pointing the same way as direction?
      3. ATR proximity   — how close is entry to S/R relative to ATR? Tight = better edge.

    EV = P(win) × RR − P(loss) × 1.0
    Positive EV means the setup has mathematical edge.
    """
    notes = []
    m15  = tf_data.get("15m", {})
    h1   = tf_data.get("1h",  {})
    rsi  = m15.get("rsi14", 50.0)
    atr  = m15.get("atr14", 0)
    close = m15.get("close", 0)
    sup  = m15.get("support")
    res  = m15.get("resistance")
    rr1  = levels.get("rr1", 1.0)

    # ── Signal 1: RSI zone ────────────────────────────────────────────────
    rsi_score = 0.5
    if direction == "long":
        if rsi <= 30:   rsi_score = 0.80; notes.append(f"RSI {rsi:.1f} — oversold, strong long edge")
        elif rsi <= 45: rsi_score = 0.65; notes.append(f"RSI {rsi:.1f} — below midline, mild long edge")
        elif rsi >= 70: rsi_score = 0.30; notes.append(f"RSI {rsi:.1f} — overbought long, risky entry")
        else:           rsi_score = 0.50; notes.append(f"RSI {rsi:.1f} — neutral zone")
    else:  # short
        if rsi >= 70:   rsi_score = 0.80; notes.append(f"RSI {rsi:.1f} — overbought, strong short edge")
        elif rsi >= 55: rsi_score = 0.65; notes.append(f"RSI {rsi:.1f} — above midline, mild short edge")
        elif rsi <= 30: rsi_score = 0.30; notes.append(f"RSI {rsi:.1f} — oversold short, risky entry")
        else:           rsi_score = 0.50; notes.append(f"RSI {rsi:.1f} — neutral zone")

    # ── Signal 2: Multi-TF structure alignment ────────────────────────────
    s1h  = h1.get("structure",  "range")
    s15m = m15.get("structure", "range")
    dir_struct = "uptrend" if direction == "long" else "downtrend"
    if s1h == dir_struct and s15m == dir_struct:
        struct_score = 0.80; notes.append("Both TFs aligned with trade direction")
    elif s1h == dir_struct or s15m == dir_struct:
        struct_score = 0.60; notes.append("One TF aligned — partial confirmation")
    elif s1h == "range" and s15m == "range":
        struct_score = 0.45; notes.append("Both TFs ranging — lower probability")
    else:
        struct_score = 0.30; notes.append("TFs misaligned — counter-trend trade")

    # ── Signal 3: ATR proximity to S/R ───────────────────────────────────
    prox_score = 0.50
    if atr > 0 and close > 0:
        if direction == "long" and sup:
            dist_to_sup = abs(close - sup)
            atr_ratio = dist_to_sup / atr
            if atr_ratio <= 0.5:
                prox_score = 0.80; notes.append(f"Entry near support ({atr_ratio:.1f}× ATR) — tight risk")
            elif atr_ratio <= 1.5:
                prox_score = 0.60; notes.append(f"Entry {atr_ratio:.1f}× ATR from support")
            else:
                prox_score = 0.40; notes.append(f"Entry far from support ({atr_ratio:.1f}× ATR)")
        elif direction == "short" and res:
            dist_to_res = abs(res - close)
            atr_ratio = dist_to_res / atr
            if atr_ratio <= 0.5:
                prox_score = 0.80; notes.append(f"Entry near resistance ({atr_ratio:.1f}× ATR) — tight risk")
            elif atr_ratio <= 1.5:
                prox_score = 0.60; notes.append(f"Entry {atr_ratio:.1f}× ATR from resistance")
            else:
                prox_score = 0.40; notes.append(f"Entry far from resistance ({atr_ratio:.1f}× ATR)")
        else:
            notes.append("No nearby S/R for proximity scoring")

    # ── Combine: equal weight average ────────────────────────────────────
    p_win = round((rsi_score + struct_score + prox_score) / 3, 3)
    p_win = max(0.10, min(0.90, p_win))   # cap at realistic range
    p_loss = round(1 - p_win, 3)

    rr = max(rr1, 0.1)
    ev = round(p_win * rr - p_loss * 1.0, 3)
    ev_label = f"EV {'+' if ev >= 0 else ''}{ev:.2f} ({'positive edge ✓' if ev > 0 else 'negative edge ✗'})"
    notes.append(ev_label)

    return p_win, ev, notes


TARGET_PROFIT_PCT     = 5.0  # default target: make 5% on account per winning trade
DEFAULT_USER_LEVERAGE = 6    # default leverage when user doesn't specify

def _suggest_leverage(account: float, risk_pct: float,
                      close: float, sl: float, tp1: float,
                      atr_pct: float, sizing: dict,
                      user_leverage: float = DEFAULT_USER_LEVERAGE,
                      target_profit_pct: float = TARGET_PROFIT_PCT) -> dict:
    """Compute leverage diagnostics for the user's chosen leverage.

    Core formula:
      target_profit_usd = account × target_profit_pct / 100
      move_pct_to_tp1   = |TP1 - entry| / entry
      needed_lev        = target_profit_usd / (notional × move_pct_to_tp1)

    User diagnostics (non-circular, independent of sizing formula):
      loss_at_user_lev  = (account × user_leverage) × stop_dist_pct
        → actual dollar loss if you post your FULL account as margin at this
          leverage and the stop is hit (i.e. Utkarsh's real all-in style).
          Deliberately uses account×leverage, NOT sizing["notional"] — the
          latter is already risk_pct-scaled, so reusing it here would apply
          leverage twice and silently multiply the shown loss by `lev` on
          top of the real number (found + fixed 2026-07-12: was showing
          risk_usd×lev, e.g. ~$6 "Loss@SL" next to a $1 "Risk" figure on a
          $10 account at 10% risk / 6x — six times the intended risk).
      lev_safety_ratio  = risk_usd / loss_at_user_lev
        → 1.0 = your all-in loss at this leverage exactly matches your risk_pct
          target · <1.0 = going all-in at this leverage loses MORE than your
          risk_pct target if stopped out · >1.0 = loses less (room to spare)
      liq_dist_pct      = (1/user_leverage - 0.005) × 100
        → how far price must move to trigger BingX liquidation (with 0.5% MMR)

    margin_to_post = notional / user_leverage
        → the USDT amount to post if you instead want to precisely cap risk
          at risk_usd via a smaller-than-all-in position (the alternative to
          going all-in — this stays risk_pct-scaled, unlike loss_at_user_lev above)
    """
    notes = []
    lev = max(user_leverage, 1.0)

    stop_dist     = abs(close - sl)    if close > 0 else 0
    tp1_dist      = abs(tp1  - close)  if close > 0 and tp1 else 0
    stop_dist_pct = stop_dist / close  if close > 0 else 0
    tp1_move_pct  = tp1_dist  / close  if close > 0 else 0
    notional      = sizing.get("notional", 0)
    risk_usd      = account * risk_pct / 100

    if stop_dist_pct <= 0 or notional <= 0 or tp1_move_pct <= 0:
        return {
            "recommended":       int(lev),
            "max_safe":          lev,
            "needed_for_target": 1,
            "target_profit_pct": target_profit_pct,
            "user_leverage":     int(lev),
            "margin_to_post":    sizing.get("margin_to_post", 0),
            "loss_at_stop":      0,
            "lev_safety_ratio":  0,
            "liq_dist_pct":      round((1 / lev - 0.005) * 100, 2),
            "actual_profit_usd": 0,
            "actual_profit_pct": 0,
            "notes":             ["insufficient data for leverage calculation"],
        }

    # ── Target-profit leverage ─────────────────────────────────────────────
    # How much leverage to clear target_profit_pct% on account at TP1?
    target_usd  = account * target_profit_pct / 100
    needed_lev  = round(target_usd / (notional * tp1_move_pct), 1)
    notes.append(
        f"Need {needed_lev}× to earn +{target_profit_pct:.0f}% on account at TP1 "
        f"({tp1_move_pct*100:.2f}% move)"
    )

    # ── User-leverage diagnostics (non-circular, all-in framing — see docstring) ──
    full_notional = account * lev
    loss_at_user_lev = full_notional * stop_dist_pct
    lev_safety_ratio = risk_usd / loss_at_user_lev if loss_at_user_lev > 0 else 0.0
    # Liquidation distance: 1/leverage minus MMR (0.5% for BingX BTC; higher for alts)
    liq_dist_pct = round((1 / lev - 0.005) * 100, 2)

    # Volatility context
    if atr_pct > 4.0:
        notes.append(f"ATR {atr_pct:.1f}% — high volatility, monitor closely")
    elif atr_pct > 2.0:
        notes.append(f"ATR {atr_pct:.1f}% — moderate volatility")
    else:
        notes.append(f"ATR {atr_pct:.1f}% — low volatility")

    stop_dist_pct_display = round(stop_dist_pct * 100, 2)
    notes.append(
        f"At {lev}×: lose ${loss_at_user_lev:.2f} if stop hit "
        f"(stop {stop_dist_pct_display}% away, liq ~{liq_dist_pct}% away)"
    )

    # ── What profit does user's leverage deliver at TP1? ──────────────────
    actual_profit_usd = round(notional * lev * tp1_move_pct, 2)
    actual_profit_pct = round(actual_profit_usd / account * 100, 1)
    notes.append(
        f"At {lev}×, TP1 returns ${actual_profit_usd:,.2f} "
        f"(+{actual_profit_pct}% on account)."
    )

    return {
        "recommended":        int(lev),
        "max_safe":           lev,
        "needed_for_target":  needed_lev,
        "target_profit_pct":  target_profit_pct,
        "user_leverage":      int(lev),
        "margin_to_post":     sizing.get("margin_to_post", 0),
        "loss_at_stop":       round(loss_at_user_lev, 4),
        "lev_safety_ratio":   round(lev_safety_ratio, 3),
        "liq_dist_pct":       liq_dist_pct,
        "actual_profit_usd":  actual_profit_usd,
        "actual_profit_pct":  actual_profit_pct,
        "notes":              notes,
    }


def _estimate_duration(tf_data: dict, levels: dict) -> dict:
    """Estimate how many hours before trade reaches TP1.

    Method:
      candles_to_tp1 = dist_to_tp1 / ATR_per_candle (15m)
      Each candle = 0.25 hours.
      Range = central estimate ± 50% (markets are noisy).

    This is a probabilistic range, not a guarantee.
    """
    notes = []
    m15   = tf_data.get("15m", {})
    close = m15.get("close", 0)
    atr   = m15.get("atr14", 0)
    tp1   = levels.get("tp1", 0)

    if not close or not atr or not tp1:
        return {"min_hours": None, "max_hours": None, "central_hours": None,
                "notes": ["insufficient data for duration estimate"]}

    dist_tp1 = abs(tp1 - close)
    # ATR is average true range per candle — expected movement per 15m bar
    # Use 60% of ATR as effective progress per candle (trending, not every candle is full ATR)
    effective_atr = atr * 0.6
    if effective_atr <= 0:
        return {"min_hours": None, "max_hours": None, "central_hours": None,
                "notes": ["ATR too small to estimate"]}

    candles_central = dist_tp1 / effective_atr
    hours_central   = round(candles_central * 0.25, 1)   # 15m = 0.25h
    hours_min       = round(hours_central * 0.5, 1)       # optimistic: 50% of central
    hours_max       = round(hours_central * 1.5, 1)       # conservative: 150% of central

    # Cap at 7 days — beyond that estimate is meaningless
    hours_max = min(hours_max, 168)

    if hours_central < 1:
        label = f"~{round(hours_central*60)}–{round(hours_max*60)} min to TP1"
    elif hours_central < 24:
        label = f"~{hours_min}–{hours_max} hrs to TP1"
    else:
        label = f"~{round(hours_min/24,1)}–{round(hours_max/24,1)} days to TP1"

    notes.append(label)
    notes.append(f"Based on {atr:.6g} ATR on 15m, dist to TP1 = {dist_tp1:.6g}")

    return {
        "min_hours":     hours_min,
        "max_hours":     hours_max,
        "central_hours": hours_central,
        "label":         label,
        "notes":         notes,
    }


def direction_to_state(direction: str) -> str:
    """Map trade direction to expected market state."""
    return "BULL" if direction == "long" else "BEAR" if direction == "short" else "RANGING"


def _score_price_action(df_15m, df_1h, tf_data: dict,
                         direction: str, funding_rate=None) -> tuple[float, dict]:
    """15% weight: candlestick + chart patterns + order blocks + confluence.

    Returns (score_0_to_1, pa_detail_dict).
    Falls back to (0.5, {}) if PA modules not available.
    """
    if not _PA_AVAILABLE or df_15m is None or df_1h is None:
        return 0.5, {}

    try:
        m15_data = tf_data.get("15m", {})
        h1_data  = tf_data.get("1h",  {})
        atr_15m  = m15_data.get("atr14", 0)
        atr_1h   = h1_data.get("atr14", 0)
        sup_15m  = m15_data.get("support")
        res_15m  = m15_data.get("resistance")
        sup_1h   = h1_data.get("support")
        res_1h   = h1_data.get("resistance")

        # Candlestick patterns on both timeframes
        cs_15m = detect_patterns(df_15m, sup_15m, res_15m, atr_15m)
        cs_1h  = detect_patterns(df_1h,  sup_1h,  res_1h,  atr_1h)

        # Chart patterns (use 1h for higher-fidelity structure)
        cp = detect_chart_patterns(df_1h, atr_1h)

        # Order blocks (15m for precision)
        ob_result = detect_order_blocks(df_15m, atr_15m)

        # Confluence
        confluence = analyze_confluence(
            tf_data, cs_15m, cs_1h, cp, ob_result,
            direction, funding_rate
        )

        # Composite PA score: confluence_score is already 0–100
        raw_score = confluence["confluence_score"] / 100.0  # → 0–1

        pa_detail = {
            "pa_score":          raw_score,
            "confluence_grade":  confluence["grade"],
            "confluence_score":  confluence["confluence_score"],
            "grade_color":       confluence["grade_color"],
            "confirming":        confluence["confirming"],
            "conflicting":       confluence["conflicting"],
            "pattern_conflict":  confluence["pattern_conflict"],
            "candlestick": {
                "patterns":      cs_15m,
                "signal":        pattern_signal(cs_15m),
            },
            "chart_patterns": {
                "patterns":      cp[:3],  # top 3
            },
            "order_blocks": {
                "result":        ob_result,
            },
        }

        return round(raw_score, 3), pa_detail

    except Exception as e:
        return 0.5, {"error": str(e)[:100]}


def _pa_evidence_notes(pa_detail: dict) -> list[str]:
    """Extract top human-readable notes from PA detail for evidence display."""
    if not pa_detail:
        return []
    notes = []
    grade = pa_detail.get("confluence_grade")
    if grade:
        notes.append(f"PA Confluence Grade: {grade}")
    notes.extend(pa_detail.get("confirming", [])[:3])
    return notes


def _narrative(symbol, direction, confidence, struct_notes, vol_notes,
               pos_notes, tf_data) -> str:
    m15 = tf_data.get("15m", {})
    close = m15.get("close", "?")
    rsi = m15.get("rsi14", "?")
    struct = m15.get("structure", "?")
    lines = [
        f"{symbol} — {direction.upper()} | Confidence {confidence}/10",
        f"Structure ({struct}): {'; '.join(struct_notes)}.",
        f"Volume: {'; '.join(vol_notes)}.",
        f"Positioning: {'; '.join(pos_notes)}.",
        f"RSI14 on 15m: {rsi} ({'above 50 — bullish bias' if isinstance(rsi, float) and rsi > 50 else 'below 50 — bearish bias' if isinstance(rsi, float) else 'n/a'}).",
    ]
    return " | ".join(lines)


def _binance_symbol(bingx_sym: str) -> str:
    """Convert BingX symbol (BTC-USDT) to Binance format (BTCUSDT)."""
    return bingx_sym.replace("-", "")


def score_symbol(src, symbol: str,
                 account: float = 100_000, risk_pct: float = 1.0,
                 secondary=None, user_leverage: float = DEFAULT_USER_LEVERAGE) -> dict:
    """Compute full trade card for one symbol.
    src = primary exchange (BingX — candles + price).
    secondary = cross-validation source (Binance — OI, funding, volume).
    """
    tf_data = {}
    _raw_dfs = {}   # store raw DataFrames for PA module (patterns need OHLCV, not just indicators)
    for tf in TIMEFRAMES:
        try:
            df = _fetch_klines(src, symbol, tf)
            _raw_dfs[tf] = df
            tf_data[tf] = analyze_timeframe(df)
        except Exception as e:
            tf_data[tf] = {"error": str(e)[:100]}
        time.sleep(0.1)

    # Primary source data
    funding_primary = src.funding(symbol) if hasattr(src, "funding") else None
    oi_primary = src.open_interest(symbol) if hasattr(src, "open_interest") else None

    # Secondary source (Binance) cross-validation
    funding_secondary = None
    oi_secondary = None
    vol_secondary = None
    if secondary is not None:
        bin_sym = _binance_symbol(symbol)
        try: funding_secondary = secondary.funding(bin_sym)
        except Exception: pass
        try: oi_secondary = secondary.open_interest(bin_sym)
        except Exception: pass

    # ── Taker ratio: aggressive-buyer/sell pressure ───────────────────────────
    # Priority 1: BingX dedicated taker ratio endpoint (works for ALL BingX pairs)
    # Priority 2: compute from klines taker_buy_vol (BingX klines don't have it)
    # Priority 3: Binance klines fallback for cross-listed pairs
    taker_ratio: float | None = None
    if hasattr(src, "taker_ratio"):
        try:
            taker_ratio = src.taker_ratio(symbol, period="15m")
        except Exception:
            taker_ratio = None
    if taker_ratio is None:
        taker_ratio = compute_taker_ratio(_raw_dfs.get("15m"))
    if taker_ratio is None and secondary is not None:
        try:
            bin_sym = _binance_symbol(symbol)
            df_bin_15m = secondary.klines(bin_sym, "15m")
            taker_ratio = compute_taker_ratio(df_bin_15m)
        except Exception:
            taker_ratio = None

    s_struct, n_struct = _score_structure(tf_data)
    s_vol, n_vol = _score_volume(tf_data)

    m15 = tf_data.get("15m", {})
    struct_1h = tf_data.get("1h", {}).get("structure", "range")
    if struct_1h == "uptrend":
        direction = "long"
    elif struct_1h == "downtrend":
        direction = "short"
    else:
        direction = "long" if m15.get("rsi14", 50) < 50 else "short"

    # ── Entry momentum (Strategy Fix Plan F2a) — data only, no scoring change ──
    # Reuses the 5m/15m raw DataFrames already fetched above — zero extra API calls.
    m5_roc_pct = _roc_pct(_raw_dfs.get("5m"), 3)    # ~last 15 min on 5m tf
    m15_roc_pct = _roc_pct(_raw_dfs.get("15m"), 1)  # last closed 15m candle
    entry_momentum = {
        "m5_roc_pct": m5_roc_pct,
        "m15_roc_pct": m15_roc_pct,
        "aligned": bool(
            (direction == "long" and m5_roc_pct is not None and m5_roc_pct > 0) or
            (direction == "short" and m5_roc_pct is not None and m5_roc_pct < 0)
        ),
    }

    s_pos, n_pos = _score_positioning(funding_primary, oi_primary,
                                       funding_secondary, oi_secondary,
                                       taker_ratio=taker_ratio,
                                       direction=direction)
    s_cat, n_cat = _score_catalyst(symbol)

    # ── Price Action scoring (15% weight when PA modules available) ───────────
    df_15m = _raw_dfs.get("15m")
    df_1h  = _raw_dfs.get("1h")
    s_pa, pa_detail = _score_price_action(
        df_15m, df_1h, tf_data, direction, funding_primary
    )
    n_pa = _pa_evidence_notes(pa_detail)

    # Formula: 35/20/15/15/15 with PA, falls back to 40/20/20/20 without
    if _PA_AVAILABLE and pa_detail and "error" not in pa_detail:
        raw = (0.35 * s_struct + 0.20 * s_vol + 0.15 * s_pos +
               0.15 * s_cat   + 0.15 * s_pa)
    else:
        raw = 0.40 * s_struct + 0.20 * s_vol + 0.20 * s_pos + 0.20 * s_cat

    confidence = round(raw * 10, 1)

    close = m15.get("close", 0)
    atr_pct = m15.get("atr_pct", 0)
    levels = _stop_target(tf_data, direction) if close > 0 else {}

    # ── Dynamic TP (Strategy Fix Plan F3a) — additive field only; TP1/2/3 unchanged ──
    if levels:
        sl_dist = abs(close - levels.get("sl", close))
        levels["tp_dyn"] = round(
            close + TP_DYN_R * sl_dist if direction == "long" else close - TP_DYN_R * sl_dist,
            6,
        )

    sizing = _size_suggestion(account, risk_pct, close, levels.get("sl", close), user_leverage)

    # ── New: probability, leverage, duration ─────────────────────────────
    p_win, ev, n_prob = _score_probability(tf_data, direction, levels)

    # ── Prefetch backtest data (blend applied AFTER Markov state is known) ──
    # bt_data and bt_raw stored here; blending happens below after hmm_state defined
    bt_data   = None
    bt_raw    = None
    bt_source = "heuristic"
    bt_blend_active = False   # True only when N >= BT_MIN_TRADES and blend fires
    if _BT_AVAILABLE:
        try:
            bt_raw = _backtest_symbol(src, symbol)
        except Exception:
            bt_raw = None

    leverage = _suggest_leverage(account, risk_pct, close,
                                 levels.get("sl", close), levels.get("tp1", close),
                                 atr_pct, sizing, user_leverage)
    duration = _estimate_duration(tf_data, levels)

    # ── Markov + HMM state analysis ──────────────────────────────────────
    markov_data = None
    hmm_data    = None
    if _MARKOV_AVAILABLE:
        try:
            markov_data = _markov_analyze(src, symbol)
            time.sleep(0.05)
        except Exception:
            pass
        try:
            hmm_data = _hmm_analyze(src, symbol)
        except Exception:
            pass

    # ── State confidence gate: if HMM confidence < 60%, apply rank penalty ─
    # Low-confidence state → market is ambiguous → penalise the overall score
    hmm_state       = hmm_data.get("state", "RANGING")   if hmm_data else "RANGING"
    hmm_confidence  = hmm_data.get("confidence", 0.5)    if hmm_data else 0.5
    markov_state    = markov_data.get("state", "RANGING") if markov_data else "RANGING"
    markov_conf     = markov_data.get("confidence", 0.5)  if markov_data else 0.5
    persistence     = markov_data.get("persistence", 0.5) if markov_data else 0.5
    forecast        = markov_data.get("forecast", {})     if markov_data else {}

    # ── Backtest blend: now that hmm_state is defined, apply blend ───────────
    # Requires N >= BT_MIN_TRADES — badge only shows when blend is actually active
    if bt_raw and bt_raw.get("total_trades", 0) >= BT_MIN_TRADES:
        bt_data = bt_raw
        bt_win_rate = None
        by_state_bt = bt_raw.get("by_state", {})
        by_dir_bt   = bt_raw.get("by_direction", {})

        # Priority: by_state[markov_state] → by_direction → overall
        cur_state = hmm_state   # use HMM state for context lookup
        if cur_state in by_state_bt:
            st_wr = by_state_bt[cur_state].get("win_rate")
            st_n  = by_state_bt[cur_state].get("trades", 0)
            if st_wr is not None and st_n >= BT_MIN_TRADES:
                bt_win_rate = st_wr
                bt_source = f"backtest·{cur_state}·{bt_raw['lookback_months']}mo ({st_n} trades)"

        if bt_win_rate is None and direction in by_dir_bt:
            dir_wr = by_dir_bt[direction].get("win_rate")
            dir_n  = by_dir_bt[direction].get("trades", 0)
            if dir_wr is not None and dir_n >= BT_MIN_TRADES:
                bt_win_rate = dir_wr
                bt_source = f"backtest·{direction}·{bt_raw['lookback_months']}mo ({dir_n} trades)"

        if bt_win_rate is None:
            overall_wr = bt_raw.get("win_rate")
            if overall_wr is not None:
                bt_win_rate = overall_wr
                n = bt_raw["total_trades"]
                bt_source = f"backtest·overall·{bt_raw['lookback_months']}mo ({n} trades)"

        if bt_win_rate is not None:
            p_win_blended = round(
                BT_BLEND_WEIGHT * bt_win_rate + (1 - BT_BLEND_WEIGHT) * p_win, 3
            )
            p_win = p_win_blended
            rr1 = levels.get("rr1", 1.0)
            p_loss = round(1 - p_win, 3)
            ev = round(p_win * max(rr1, 0.1) - p_loss * 1.0, 3)
            bt_blend_active = True
            n_prob.append(
                f"📊 Win rate grounded in {bt_source}: {bt_win_rate:.0%} historical (TP1)"
            )

    # States must agree with trade direction; penalise if conflicting
    state_aligned = True
    if direction == "long"  and hmm_state == "BEAR":   state_aligned = False
    if direction == "short" and hmm_state == "BULL":   state_aligned = False

    # Confidence modifier: ranges from -1.5 to +1.0 on the 10-point scale
    if hmm_confidence < 0.45:
        state_modifier = -1.5   # very uncertain — penalise hard
    elif hmm_confidence < 0.60:
        state_modifier = -0.5   # moderate uncertainty
    elif not state_aligned:
        state_modifier = -1.0   # state opposes trade direction
    elif hmm_state == direction_to_state(direction) and hmm_confidence >= 0.70:
        state_modifier = +1.0   # state strongly confirms direction
    else:
        state_modifier = 0.0

    confidence_after_state = round(max(0.0, min(10.0, confidence + state_modifier)), 1)

    # ── EV & R/R penalty: poor trade math should suppress confidence ──────
    ev_rr_modifier = 0.0
    ev_rr_notes = []

    rr1_val = levels.get("rr1", 1.0) or 1.0
    if rr1_val < 1.0:
        # Risk > reward — penalise proportionally (worst: rr=0 → -1.5, rr=0.99 → -0.015)
        rr_penalty = round(-1.5 * (1.0 - rr1_val), 2)
        ev_rr_modifier += rr_penalty
        ev_rr_notes.append(f"R/R {rr1_val:.2f}× < 1.0 — risk exceeds reward ({rr_penalty:+.1f})")
    elif rr1_val >= 2.0:
        ev_rr_modifier += 0.3
        ev_rr_notes.append(f"R/R {rr1_val:.2f}× — excellent reward ratio (+0.3)")
    elif rr1_val >= 1.5:
        ev_rr_modifier += 0.1
        ev_rr_notes.append(f"R/R {rr1_val:.2f}× — good reward ratio (+0.1)")

    if ev < -0.20:
        ev_penalty = round(max(-1.5, ev), 2)   # floor at -1.5
        ev_rr_modifier += ev_penalty
        ev_rr_notes.append(f"EV {ev:+.2f} — strongly negative expected value ({ev_penalty:+.1f})")
    elif ev < 0:
        ev_rr_modifier -= 0.5
        ev_rr_notes.append(f"EV {ev:+.2f} — negative expected value (-0.5)")
    elif ev > 0.30:
        ev_rr_modifier += 0.3
        ev_rr_notes.append(f"EV {ev:+.2f} — strong positive expected value (+0.3)")
    elif ev > 0:
        ev_rr_modifier += 0.1
        ev_rr_notes.append(f"EV {ev:+.2f} — positive expected value (+0.1)")

    confidence_adjusted = round(max(0.0, min(10.0, confidence_after_state + ev_rr_modifier)), 1)
    n_prob.extend(ev_rr_notes)   # surface EV/RR penalty in probability notes

    # ── Hard veto: R/R < 1.0 is mathematically a losing trade ───────────────
    # Even at 70% win rate, you cannot survive R/R = 0.21 long-term.
    # Breakeven win rate = 1 / (1 + RR). At RR=0.21 → need 83% win rate.
    # We suppress the trade signal entirely and return a vetoed card.
    rr_veto = rr1_val < 1.0
    veto_reason = None
    if rr_veto:
        breakeven_wr = round(1 / (1 + rr1_val) * 100, 0)
        veto_reason = (
            f"R/R = {rr1_val:.2f}× — breakeven requires {breakeven_wr:.0f}% win rate. "
            f"TP1 is too close to entry (resistance-capped). "
            f"Wait for a wider setup or skip this trade."
        )

    return {
        "symbol": symbol,
        "tv_symbol": src.tv_symbol(symbol),
        "direction": direction,
        "vetoed": rr_veto,
        "veto_reason": veto_reason,
        "confidence": confidence_adjusted,
        "confidence_raw": confidence,
        "confidence_after_state": confidence_after_state,
        "ev_rr_modifier": round(ev_rr_modifier, 2),
        "narrative": _narrative(symbol, direction, confidence_adjusted,
                                n_struct, n_vol, n_pos, tf_data),
        "close": close,
        "levels": levels,
        "sizing": sizing,
        "entry_momentum": entry_momentum,
        # ── Probability & EV ──
        "probability": {
            "p_win":       p_win,
            "p_loss":      round(1 - p_win, 3),
            "ev":          ev,
            "notes":       n_prob,
            "source":      bt_source,
            # bt_grounded is TRUE only when the blend actually fired (N >= BT_MIN_TRADES)
            # NOT just because backtest data exists — fixes the false "Data Grounded" badge
            "bt_grounded": bt_blend_active,
        },
        # ── Backtest summary (inline, for card display) ──
        "backtest_summary": {
            "total_trades":    bt_data.get("total_trades")    if bt_data else None,
            "win_rate":        bt_data.get("win_rate")        if bt_data else None,       # TP1
            "win_rate_tp1":    bt_data.get("win_rate_tp1")    if bt_data else None,
            "win_rate_tp2":    bt_data.get("win_rate_tp2")    if bt_data else None,
            "avg_r":           bt_data.get("avg_r")           if bt_data else None,
            "avg_r_tp1":       bt_data.get("avg_r_tp1")       if bt_data else None,
            "avg_r_tp2":       bt_data.get("avg_r_tp2")       if bt_data else None,
            "max_drawdown_r":  bt_data.get("max_drawdown_r")  if bt_data else None,
            "lookback_months": bt_data.get("lookback_months") if bt_data else None,
            "candle_interval": bt_data.get("candle_interval") if bt_data else None,
            "by_state":        bt_data.get("by_state")        if bt_data else None,
            "equity_curve":    bt_data.get("equity_curve")    if bt_data else None,
            "blend_active":    bt_blend_active,
        } if bt_data else None,
        # ── Leverage ──
        "leverage": leverage,
        # ── Duration estimate ──
        "duration": duration,
        # ── Market State (Markov + HMM) ──
        "market_state": {
            "markov": {
                "state":       markov_state,
                "confidence":  markov_conf,
                "persistence": persistence,
                "forecast":    forecast,
                "reasons":     markov_data.get("reasons", [])    if markov_data else [],
                "lookahead_safe": True,
            } if markov_data else None,
            "hmm": {
                "state":       hmm_state,
                "confidence":  hmm_confidence,
                "state_probs": hmm_data.get("state_probs", {})   if hmm_data else {},
                "observables": hmm_data.get("observables", {})   if hmm_data else {},
                "reasons":     hmm_data.get("reasons", [])       if hmm_data else [],
                "lookahead_safe": True,
            } if hmm_data else None,
            "aligned_with_trade": state_aligned,
            "state_modifier":     state_modifier,
        },
        "evidence": {
            "structure":   {"score": round(s_struct * 10, 1), "notes": n_struct},
            "volume":      {"score": round(s_vol * 10, 1),    "notes": n_vol},
            "positioning": {"score": round(s_pos * 10, 1), "notes": n_pos,
                            "taker_ratio": taker_ratio},
            "catalyst":    {"score": round(s_cat * 10, 1),    "notes": n_cat},
            "price_action": {"score": round(s_pa * 10, 1),   "notes": n_pa},
        },
        # ── Price Action detail (patterns, OBs, confluence) ──
        "price_action": pa_detail if pa_detail else None,
        "pattern_direction_conflict": pa_detail.get("pattern_conflict", False) if pa_detail else False,
        "pa_available": _PA_AVAILABLE,
        # ── Taker ratio (aggressive buyer pressure, last 10 closed 15m candles) ──
        # None = taker_buy_vol not yet populated by exchange.py
        "taker_ratio": round(taker_ratio, 4) if taker_ratio is not None else None,
        "timeframes": tf_data,
        "funding_rate": funding_primary if funding_primary is not None else funding_secondary,
        "funding_bingx": funding_primary,
        "funding_binance": funding_secondary,
        "open_interest": oi_primary if oi_primary is not None else oi_secondary,
        "oi_bingx": oi_primary,
        "oi_binance": oi_secondary,
        "source": src.name,
        "secondary_source": secondary.name if secondary else None,
        "cross_validated": secondary is not None,
    }
