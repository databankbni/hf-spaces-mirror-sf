"""Market Signals — signals.py  (v2, event-based)

ARCHITECTURE CHANGE from v1:
  Old: 5 detectors → combined score gate (≥7 + ≥2 detectors) → almost always 0 signals
  New: 5 independent event detectors, each self-qualifies on a crossover / threshold
       crossing. No combined gate. A coin can fire 0-5 alerts in one scan.

Five detectors:
  1. RSI Extreme Cross   — RSI crossed into/out of oversold (30) or overbought (70)
  2. Volume Surge        — current candle volume ≥ 2× 7-day hourly average
  3. BB Squeeze Release  — Bollinger width just expanded ≥15% from its squeeze low
  4. Funding Extreme     — funding rate 10× above normal or negative (squeeze risk)
  5. 24h Price Surge     — coin moved ≥8% or ranged ≥12% in the last 24h

Coin universe:
  - Volume ranks 6-50 (skip top 5 ultra-stable coins; mid-caps are more volatile)
  - Always include BTC-USDT + ETH-USDT as market-wide anchors

Cache: 5 min per symbol
"""
from __future__ import annotations
import math, time

# ── Cache ─────────────────────────────────────────────────────────────────────
_sig_cache: dict = {}   # {symbol: {"alerts": list, "ts": float}}
SIG_TTL = 300           # 5 minutes

# ── Helpers ───────────────────────────────────────────────────────────────────

def _rma(vals: list, length: int) -> list:
    """Wilder's smoothed moving average (matches TradingView RSI formula)."""
    alpha = 1.0 / length
    result = [float("nan")] * len(vals)
    for i in range(len(vals)):
        if i < length - 1:
            continue
        if i == length - 1:
            result[i] = sum(vals[:length]) / length
        else:
            prev = result[i - 1]
            result[i] = alpha * vals[i] + (1 - alpha) * prev
    return result


def _compute_rsi(close_list: list, length: int = 14) -> list:
    """RSI-14 for every candle. Returns list of same length (leading NaNs)."""
    if len(close_list) < length + 1:
        return [float("nan")] * len(close_list)
    deltas = [close_list[i] - close_list[i - 1] for i in range(1, len(close_list))]
    gains  = [max(d, 0.0) for d in deltas]
    losses = [abs(min(d, 0.0)) for d in deltas]
    avg_g = _rma([0.0] + gains, length)
    avg_l = _rma([0.0] + losses, length)
    rsi = [float("nan")]  # align: first value has no delta
    for g, l in zip(avg_g, avg_l):
        if math.isnan(g) or math.isnan(l):
            rsi.append(float("nan"))
        elif l == 0:
            rsi.append(100.0)
        else:
            rsi.append(100.0 - 100.0 / (1.0 + g / l))
    return rsi[:len(close_list)]


def _compute_atr(df, length: int = 14) -> list:
    """ATR via Wilder's RMA. Returns list same length as df."""
    highs  = list(df["high"].astype(float))
    lows   = list(df["low"].astype(float))
    closes = list(df["close"].astype(float))
    trs = [highs[0] - lows[0]]
    for i in range(1, len(highs)):
        trs.append(max(
            highs[i] - lows[i],
            abs(highs[i] - closes[i - 1]),
            abs(lows[i]  - closes[i - 1]),
        ))
    return _rma(trs, length)


# ─────────────────────────────────────────────────────────────────────────────
# DETECTOR 1 — RSI EXTREME CROSS
# ─────────────────────────────────────────────────────────────────────────────

def _detect_rsi_cross(df) -> list[dict]:
    """
    Fires when RSI crosses UP through 30 (oversold exit → bullish)
              or crosses DOWN through 70 (overbought exit → bearish).
    Also fires at extreme levels ≤20 or ≥80 without requiring a cross.

    Uses 1h closed candles (iloc[:-1] to exclude forming candle).
    """
    alerts = []
    try:
        closed = df.iloc[:-1]
        if len(closed) < 20:
            return []

        close_list = list(closed["close"].astype(float))
        rsi_vals = _compute_rsi(close_list, 14)
        if len(rsi_vals) < 2:
            return []

        rsi_now  = rsi_vals[-1]
        rsi_prev = rsi_vals[-2]
        if math.isnan(rsi_now) or math.isnan(rsi_prev):
            return []

        price = close_list[-1]

        # Bullish: crossed UP through oversold line
        if rsi_prev <= 30 and rsi_now > 30:
            alerts.append({
                "signal_type":  "rsi_cross",
                "signal_label": "RSI Oversold Exit",
                "direction":    "long",
                "urgency":      "high",
                "value":        round(rsi_now, 1),
                "threshold":    30,
                "description":  f"RSI crossed UP: {rsi_prev:.1f} → {rsi_now:.1f} — exiting oversold zone (bullish reversal signal)",
                "close":        price,
            })
        # Bearish: crossed DOWN through overbought line
        elif rsi_prev >= 70 and rsi_now < 70:
            alerts.append({
                "signal_type":  "rsi_cross",
                "signal_label": "RSI Overbought Exit",
                "direction":    "short",
                "urgency":      "high",
                "value":        round(rsi_now, 1),
                "threshold":    70,
                "description":  f"RSI crossed DOWN: {rsi_prev:.1f} → {rsi_now:.1f} — exiting overbought zone (bearish reversal signal)",
                "close":        price,
            })
        # Extreme oversold — even without a cross
        elif rsi_now <= 20:
            alerts.append({
                "signal_type":  "rsi_cross",
                "signal_label": "RSI Extreme Oversold",
                "direction":    "long",
                "urgency":      "high",
                "value":        round(rsi_now, 1),
                "threshold":    20,
                "description":  f"RSI at {rsi_now:.1f} — extreme oversold territory, bounce probability elevated",
                "close":        price,
            })
        # Extreme overbought — even without a cross
        elif rsi_now >= 80:
            alerts.append({
                "signal_type":  "rsi_cross",
                "signal_label": "RSI Extreme Overbought",
                "direction":    "short",
                "urgency":      "high",
                "value":        round(rsi_now, 1),
                "threshold":    80,
                "description":  f"RSI at {rsi_now:.1f} — extreme overbought territory, pullback risk elevated",
                "close":        price,
            })
    except Exception:
        pass
    return alerts


# ─────────────────────────────────────────────────────────────────────────────
# DETECTOR 2 — VOLUME SURGE
# ─────────────────────────────────────────────────────────────────────────────

def _detect_volume_surge(df) -> list[dict]:
    """
    Fires when most recent closed candle volume ≥ 2× 7-day (168h) average.
    Requires ≥170 candles. Direction from candle colour.
    """
    alerts = []
    try:
        closed = df.iloc[:-1]
        if len(closed) < 170:
            return []

        vol = list(closed["volume"].astype(float))
        current_vol = vol[-1]
        baseline    = sum(vol[-168:-1]) / 167  # 7d avg excluding current

        if baseline <= 0:
            return []

        surge_ratio = current_vol / baseline
        if surge_ratio < 2.0:
            return []

        closes = list(closed["close"].astype(float))
        opens  = list(closed["open"].astype(float))
        price  = closes[-1]
        direction = "long" if closes[-1] >= opens[-1] else "short"

        alerts.append({
            "signal_type":  "volume_surge",
            "signal_label": "Volume Surge",
            "direction":    direction,
            "urgency":      "high" if surge_ratio >= 4.0 else "medium",
            "value":        round(surge_ratio, 2),
            "threshold":    2.0,
            "description":  f"Volume {surge_ratio:.1f}× the 7-day average — large player activity detected ({'bullish' if direction == 'long' else 'bearish'} candle)",
            "close":        price,
        })
    except Exception:
        pass
    return alerts


# ─────────────────────────────────────────────────────────────────────────────
# DETECTOR 3 — BOLLINGER BAND SQUEEZE RELEASE
# ─────────────────────────────────────────────────────────────────────────────

def _detect_bb_squeeze_release(df) -> list[dict]:
    """
    Fires when BB width just expanded ≥15% above its 20-period squeeze low
    AND candle range is ≥1× ATR (confirms actual move, filters noise).

    BB width = (upper - lower) / middle  — normalised to price scale.
    """
    alerts = []
    try:
        import pandas as pd
        closed = df.iloc[:-1]
        if len(closed) < 42:
            return []

        close = closed["close"].astype(float)
        n = 20
        bb_mid   = close.rolling(n).mean()
        bb_std   = close.rolling(n).std(ddof=0)
        bb_upper = bb_mid + 2 * bb_std
        bb_lower = bb_mid - 2 * bb_std
        bb_width = ((bb_upper - bb_lower) / bb_mid).dropna()

        if len(bb_width) < 21:
            return []

        width_now   = float(bb_width.iloc[-1])
        squeeze_low = float(bb_width.iloc[-21:-1].min())  # min of last 20 (excl current)

        if math.isnan(width_now) or math.isnan(squeeze_low) or squeeze_low <= 0:
            return []

        expansion_ratio = width_now / squeeze_low
        if expansion_ratio < 1.15:
            return []

        # Confirm with ATR: candle range must be ≥ 1× ATR
        atr_vals     = _compute_atr(closed, 14)
        atr_now      = atr_vals[-1]
        candle_range = float(closed["high"].iloc[-1]) - float(closed["low"].iloc[-1])

        if math.isnan(atr_now) or atr_now <= 0 or candle_range < atr_now:
            return []

        price     = float(closed["close"].iloc[-1])
        open_p    = float(closed["open"].iloc[-1])
        direction = "long" if price >= open_p else "short"

        alerts.append({
            "signal_type":  "bb_squeeze",
            "signal_label": "Volatility Squeeze Breakout",
            "direction":    direction,
            "urgency":      "high" if expansion_ratio >= 1.5 else "medium",
            "value":        round(expansion_ratio, 2),
            "threshold":    1.15,
            "description":  f"BB width expanded {expansion_ratio:.1f}× from squeeze low — volatility coil releasing {'upward' if direction == 'long' else 'downward'}",
            "close":        price,
        })
    except Exception:
        pass
    return alerts


# ─────────────────────────────────────────────────────────────────────────────
# DETECTOR 4 — FUNDING RATE EXTREME
# ─────────────────────────────────────────────────────────────────────────────

def _detect_funding_extreme(symbol: str, src, secondary=None) -> list[dict]:
    """
    BingX baseline funding: ~0.005% per 8h.
    Thresholds:
      Bearish (long-squeeze risk): fr_pct > +0.05%  (10× normal)
      Bullish (short-squeeze risk): fr_pct < -0.01%  (shorts paying longs)
    """
    alerts = []
    try:
        fr = None
        try:
            fr = src.funding(symbol)
        except Exception:
            pass
        if fr is None and secondary:
            try:
                fr = secondary.funding(symbol.replace("-", ""))
            except Exception:
                pass
        if fr is None:
            return []

        fr_pct = float(fr) * 100

        if fr_pct > 0.05:
            multiple = fr_pct / 0.005
            alerts.append({
                "signal_type":  "funding_extreme",
                "signal_label": "Extreme Funding — Long Squeeze Risk",
                "direction":    "short",
                "urgency":      "high" if fr_pct > 0.10 else "medium",
                "value":        round(fr_pct, 4),
                "threshold":    0.05,
                "description":  f"Funding rate {fr_pct:.4f}% ({multiple:.0f}× normal) — longs massively overcrowded, forced liquidation risk",
                "close":        None,
            })
        elif fr_pct < -0.01:
            alerts.append({
                "signal_type":  "funding_extreme",
                "signal_label": "Negative Funding — Short Squeeze Risk",
                "direction":    "long",
                "urgency":      "high",
                "value":        round(fr_pct, 4),
                "threshold":    -0.01,
                "description":  f"Funding rate {fr_pct:.4f}% (negative) — shorts paying longs, short-squeeze conditions building",
                "close":        None,
            })
    except Exception:
        pass
    return alerts


# ─────────────────────────────────────────────────────────────────────────────
# DETECTOR 5 — 24H PRICE SURGE
# ─────────────────────────────────────────────────────────────────────────────

def _detect_price_surge(ticker: dict) -> list[dict]:
    """
    Zero extra API calls — uses pre-fetched 24h ticker.
    Fires when: |change_24h_pct| >= 8%  OR  range_24h_pct >= 12%
    """
    alerts = []
    try:
        change  = float(ticker.get("change_24h_pct") or 0)
        high    = float(ticker.get("high") or 0)
        low     = float(ticker.get("low") or 0)
        price   = float(ticker.get("last_price") or 0)
        vol_usd = float(ticker.get("quote_volume_usd") or 0)

        range_pct = ((high - low) / low * 100) if low > 0 else 0

        if abs(change) >= 8:
            direction = "long" if change > 0 else "short"
            alerts.append({
                "signal_type":  "price_surge",
                "signal_label": "24h Price Surge",
                "direction":    direction,
                "urgency":      "high" if abs(change) >= 15 else "medium",
                "value":        round(change, 2),
                "threshold":    8.0 if change > 0 else -8.0,
                "description":  f"{'Up' if change > 0 else 'Down'} {abs(change):.1f}% in 24h — strong momentum, likely news or whale activity",
                "close":        price,
                "volume_usd":   vol_usd,
            })
        elif range_pct >= 12:
            direction = "long" if change >= 0 else "short"
            alerts.append({
                "signal_type":  "price_surge",
                "signal_label": "High Volatility Day",
                "direction":    direction,
                "urgency":      "medium",
                "value":        round(range_pct, 2),
                "threshold":    12.0,
                "description":  f"24h range {range_pct:.1f}% (H:{high:.4g} / L:{low:.4g}) — high volatility session, catalyst likely present",
                "close":        price,
                "volume_usd":   vol_usd,
            })
    except Exception:
        pass
    return alerts


# ─────────────────────────────────────────────────────────────────────────────
# ENRICHMENT
# ─────────────────────────────────────────────────────────────────────────────

def _enrich(alert: dict, symbol: str, src, ticker: dict | None) -> dict:
    """Attach symbol, tv_symbol, change_24h_pct, volume_usd, ts."""
    try:
        tv = src.tv_symbol(symbol) if hasattr(src, "tv_symbol") else symbol.replace("-", "")
    except Exception:
        tv = symbol.replace("-", "")
    alert.setdefault("close",      ticker.get("last_price")      if ticker else None)
    alert.setdefault("volume_usd", ticker.get("quote_volume_usd") if ticker else None)
    alert["symbol"]         = symbol
    alert["tv_symbol"]      = tv
    alert["change_24h_pct"] = ticker.get("change_24h_pct") if ticker else None
    alert["ts"]             = time.time()
    return alert


# ─────────────────────────────────────────────────────────────────────────────
# SCAN ONE SYMBOL
# ─────────────────────────────────────────────────────────────────────────────

def scan_symbol(src, symbol: str, ticker_data: dict | None = None,
                secondary=None) -> list[dict]:
    """Run all 5 detectors. Returns list of alert dicts (0-5 per coin)."""
    cached = _sig_cache.get(symbol)
    if cached and time.time() - cached["ts"] < SIG_TTL:
        return cached["alerts"]

    alerts = []
    try:
        df_1h = None
        try:
            df_1h = src.klines(symbol, "1h")
        except Exception:
            pass

        if df_1h is not None and len(df_1h) >= 20:
            for a in _detect_rsi_cross(df_1h):
                alerts.append(_enrich(a, symbol, src, ticker_data))

        if df_1h is not None and len(df_1h) >= 170:
            for a in _detect_volume_surge(df_1h):
                alerts.append(_enrich(a, symbol, src, ticker_data))

        if df_1h is not None and len(df_1h) >= 42:
            for a in _detect_bb_squeeze_release(df_1h):
                alerts.append(_enrich(a, symbol, src, ticker_data))

        for a in _detect_funding_extreme(symbol, src, secondary):
            alerts.append(_enrich(a, symbol, src, ticker_data))

        if ticker_data:
            for a in _detect_price_surge(ticker_data):
                alerts.append(_enrich(a, symbol, src, ticker_data))

    except Exception:
        pass

    _sig_cache[symbol] = {"alerts": alerts, "ts": time.time()}
    return alerts


# ─────────────────────────────────────────────────────────────────────────────
# BUILD COIN UNIVERSE
# ─────────────────────────────────────────────────────────────────────────────

def build_signal_universe(src) -> tuple[list, dict]:
    """
    Select coins to scan + pre-fetch ticker data.
    Skip top 5 by volume (too stable). Take ranks 6-50 (mid-caps = more volatile).
    Always append BTC-USDT + ETH-USDT as market anchors.

    Returns: (symbol_list, ticker_map)
    """
    try:
        perps = src.universe()
        tickers = src.tickers()
        ticker_map = {t["symbol"]: t for t in tickers if "symbol" in t}

        rows = [
            t for t in tickers
            if t.get("symbol") in perps
            and t.get("quote_volume_usd", 0) > 500_000
        ]
        rows.sort(key=lambda r: r.get("quote_volume_usd", 0), reverse=True)

        # Ranks 6-50 (0-indexed: [5:50])
        mid_cap = rows[5:50]
        symbols = [r["symbol"] for r in mid_cap]

        # Anchors — always included
        for anchor in ("BTC-USDT", "ETH-USDT"):
            if anchor not in symbols:
                symbols.append(anchor)

        return symbols, ticker_map

    except Exception:
        return ["BTC-USDT", "ETH-USDT", "SOL-USDT", "BNB-USDT", "XRP-USDT"], {}


# ─────────────────────────────────────────────────────────────────────────────
# SCAN UNIVERSE
# ─────────────────────────────────────────────────────────────────────────────

_URGENCY_ORDER = {"high": 0, "medium": 1}
_TYPE_ORDER    = {
    "rsi_cross":       0,   # Crossover event — most actionable
    "bb_squeeze":      1,   # Structural breakout
    "funding_extreme": 2,   # Squeeze risk
    "volume_surge":    3,   # Momentum
    "price_surge":     4,   # Already moving (lagging indicator)
}

def scan_universe(src, symbols: list, secondary=None,
                  ticker_map: dict | None = None) -> list[dict]:
    """Scan all symbols. Returns flat sorted list of all alerts."""
    all_alerts = []
    tm = ticker_map or {}

    for sym in symbols:
        try:
            ticker = tm.get(sym)
            alerts = scan_symbol(src, sym, ticker_data=ticker, secondary=secondary)
            all_alerts.extend(alerts)
            time.sleep(0.06)
        except Exception:
            continue

    # Sort: high urgency first → signal type priority → magnitude
    all_alerts.sort(key=lambda a: (
        _URGENCY_ORDER.get(a.get("urgency", "medium"), 99),
        _TYPE_ORDER.get(a.get("signal_type", ""), 99),
        -abs(float(a.get("value") or 0)),
    ))

    return all_alerts
