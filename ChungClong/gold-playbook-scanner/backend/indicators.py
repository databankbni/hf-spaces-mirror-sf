"""
Technical indicator + structure detection helpers for the Gold Playbook Scanner.
Pure-python (no heavy deps). Operates on lists of OHLCV dicts:
    candle = {"t": epoch, "o":..., "h":..., "l":..., "c":..., "v":...}
"""
from __future__ import annotations
from typing import List, Dict, Optional, Tuple

Candle = Dict[str, float]


def sma(values: List[float], period: int) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(values)
    if len(values) < period:
        return out
    s = sum(values[:period])
    out[period - 1] = s / period
    for i in range(period, len(values)):
        s += values[i] - values[i - period]
        out[i] = s / period
    return out


def smma(values: List[float], period: int) -> List[Optional[float]]:
    """Smoothed MA (Wilder) — matches TradingView '3SMMA close'."""
    out: List[Optional[float]] = [None] * len(values)
    if len(values) < period:
        return out
    prev = sum(values[:period]) / period
    out[period - 1] = prev
    for i in range(period, len(values)):
        prev = (prev * (period - 1) + values[i]) / period
        out[i] = prev
    return out


def atr(candles: List[Candle], period: int = 14) -> List[Optional[float]]:
    trs: List[float] = []
    for i, c in enumerate(candles):
        if i == 0:
            trs.append(c["h"] - c["l"])
        else:
            pc = candles[i - 1]["c"]
            trs.append(max(c["h"] - c["l"], abs(c["h"] - pc), abs(c["l"] - pc)))
    return smma(trs, period)


def swing_points(candles: List[Candle], left: int = 3, right: int = 3) -> Tuple[List[int], List[int]]:
    highs, lows = [], []
    n = len(candles)
    for i in range(left, n - right):
        h, l = candles[i]["h"], candles[i]["l"]
        if all(h >= candles[i - k]["h"] for k in range(1, left + 1)) and \
           all(h >= candles[i + k]["h"] for k in range(1, right + 1)):
            highs.append(i)
        if all(l <= candles[i - k]["l"] for k in range(1, left + 1)) and \
           all(l <= candles[i + k]["l"] for k in range(1, right + 1)):
            lows.append(i)
    return highs, lows


def classify_trend(candles: List[Candle], lookback: int = 50) -> Dict:
    closes = [c["c"] for c in candles]
    if len(closes) < 60:
        return {"trend": "unknown", "strength": 0, "detail": "not enough data"}
    ma21 = smma(closes, 21)
    ma50 = smma(closes, 50)
    ma200 = smma(closes, 200) if len(closes) >= 200 else [None] * len(closes)
    price = closes[-1]
    m21, m50, m200 = ma21[-1], ma50[-1], ma200[-1]
    slope = 0.0
    if ma21[-lookback] is not None and ma21[-1] is not None:
        slope = (ma21[-1] - ma21[-lookback]) / lookback
    bull_stack = m50 is not None and price > m21 > m50
    bear_stack = m50 is not None and price < m21 < m50
    if m200 is not None:
        bull_stack = bull_stack and m50 > m200
        bear_stack = bear_stack and m50 < m200
    window = candles[-lookback:]
    hi = max(c["h"] for c in window)
    lo = min(c["l"] for c in window)
    rng_pct = (hi - lo) / price * 100
    if bull_stack and slope > 0:
        trend, strength = "up", min(100, 50 + abs(slope) / price * 100000)
    elif bear_stack and slope < 0:
        trend, strength = "down", min(100, 50 + abs(slope) / price * 100000)
    else:
        trend, strength = "side", max(0, 50 - rng_pct)
    return {
        "trend": trend,
        "strength": round(strength, 1),
        "detail": {
            "price": round(price, 2),
            "ma21": round(m21, 2) if m21 else None,
            "ma50": round(m50, 2) if m50 else None,
            "ma200": round(m200, 2) if m200 else None,
            "bull_stack": bull_stack,
            "bear_stack": bear_stack,
            "range_pct": round(rng_pct, 2),
        },
    }


def volume_trend(candles: List[Candle], period: int = 10) -> str:
    vols = [c.get("v", 0) or 0 for c in candles[-period:]]
    if len(vols) < period or sum(vols) == 0:
        return "unknown"
    fh = sum(vols[: period // 2]) / (period // 2)
    sh = sum(vols[period // 2:]) / (period - period // 2)
    if sh < fh * 0.85:
        return "falling"
    if sh > fh * 1.15:
        return "rising"
    return "flat"


def fib_levels(low: float, high: float) -> Dict[str, float]:
    diff = high - low
    return {
        "0": round(high, 2),
        "0.236": round(high - 0.236 * diff, 2),
        "0.382": round(high - 0.382 * diff, 2),
        "0.5": round(high - 0.5 * diff, 2),
        "0.618": round(high - 0.618 * diff, 2),
        "0.786": round(high - 0.786 * diff, 2),
        "1": round(low, 2),
        "1.618ext": round(low - 0.618 * diff, 2),
    }


def candle_body_ratio(c: Candle) -> Dict[str, float]:
    rng = (c["h"] - c["l"]) or 1e-9
    body = abs(c["c"] - c["o"])
    upper_wick = c["h"] - max(c["c"], c["o"])
    lower_wick = min(c["c"], c["o"]) - c["l"]
    return {
        "body_pct": round(body / rng, 3),
        "upper_wick_pct": round(upper_wick / rng, 3),
        "lower_wick_pct": round(lower_wick / rng, 3),
        "bullish": c["c"] >= c["o"],
    }


def rsi(candles: List[Candle], period: int = 14) -> List[Optional[float]]:
    """Wilder's RSI. Returns one value per candle (None for first `period` candles)."""
    closes = [c["c"] for c in candles]
    out: List[Optional[float]] = [None] * len(closes)
    if len(closes) < period + 1:
        return out
    # First average gain/loss
    gains, losses = [], []
    for i in range(1, period + 1):
        diff = closes[i] - closes[i - 1]
        gains.append(max(diff, 0))
        losses.append(max(-diff, 0))
    avg_g = sum(gains) / period
    avg_l = sum(losses) / period
    if avg_l == 0:
        out[period] = 100.0
    else:
        rs = avg_g / avg_l
        out[period] = round(100.0 - 100.0 / (1.0 + rs), 2)
    # Subsequent values with Wilder's smoothing
    for i in range(period + 1, len(closes)):
        diff = closes[i] - closes[i - 1]
        gain = max(diff, 0)
        loss = max(-diff, 0)
        avg_g = (avg_g * (period - 1) + gain) / period
        avg_l = (avg_l * (period - 1) + loss) / period
        if avg_l == 0:
            out[i] = 100.0
        else:
            rs = avg_g / avg_l
            out[i] = round(100.0 - 100.0 / (1.0 + rs), 2)
    return out


def rsi_divergence(candles: List[Candle], rsi_vals: List[Optional[float]],
                   lookback: int = 20) -> Dict[str, any]:
    """Detect RSI divergence on the last N candles.
    Returns {'type': 'bullish'|'bearish'|'none', 'strength': 0-3, 'note': '...'}"""
    if len(candles) < lookback or len(rsi_vals) < lookback:
        return {"type": "none", "strength": 0, "note": "數據不足"}
    # Find recent swing highs/lows in price and RSI
    closes = [c["c"] for c in candles[-lookback:]]
    rsis = [r for r in rsi_vals[-lookback:] if r is not None]
    if len(rsis) < 10:
        return {"type": "none", "strength": 0, "note": "RSI 數據不足"}
    price_high = max(closes)
    price_high_i = closes.index(price_high)
    price_low = min(closes)
    price_low_i = closes.index(price_low)
    rsi_high = max(rsis)
    rsi_high_i = rsis.index(rsi_high)
    rsi_low = min(rsis)
    rsi_low_i = rsis.index(rsi_low)
    # Bearish divergence: price makes higher high, RSI makes lower high
    bearish = False
    bear_note = ""
    if price_high_i > 0 and rsi_high_i > 0:
        # Check if price made a higher high than the previous swing
        prev_high = max(closes[:price_high_i])
        prev_rsi_high = max(rsis[:rsi_high_i])
        if price_high > prev_high and rsi_high < prev_rsi_high:
            bearish = True
            bear_note = "價創高但 RSI 冇跟 → 熊背馳"
    # Bullish divergence: price makes lower low, RSI makes higher low
    bullish = False
    bull_note = ""
    if price_low_i > 0 and rsi_low_i > 0:
        prev_low = min(closes[:price_low_i])
        prev_rsi_low = min(rsis[:rsi_low_i])
        if price_low < prev_low and rsi_low > prev_rsi_low:
            bullish = True
            bull_note = "價創低但 RSI 冇跟 → 牛背馳"
    # Overbought / oversold
    last_rsi = rsis[-1] if rsis else 50
    ob_os = ""
    if last_rsi >= 70:
        ob_os = "超買區 (RSI ≥ 70)"
    elif last_rsi <= 30:
        ob_os = "超賣區 (RSI ≤ 30)"
    strength = 0
    if bearish:
        strength = 2 if last_rsi >= 70 else 1
    if bullish:
        strength = 2 if last_rsi <= 30 else 1
    return {
        "type": "bearish" if bearish else ("bullish" if bullish else "none"),
        "strength": strength,
        "last_rsi": round(last_rsi, 1),
        "ob_os": ob_os,
        "note": bear_note or bull_note or ob_os or "正常",
    }

