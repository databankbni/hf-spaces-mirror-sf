"""Rule-based Buy / Hold / Sell signal from classic technicals.

Each rule votes; the weighted score maps to a signal. Every vote is
returned so the dashboard can show *why*, not just *what*.
"""
import pandas as pd

from .indicators import add_indicators


def compute_signal(df: pd.DataFrame) -> dict:
    data = add_indicators(df)
    row = data.iloc[-1]
    votes = []

    def vote(name: str, direction: int, weight: float, reason: str):
        votes.append({
            "rule": name,
            "vote": "bullish" if direction > 0 else ("bearish" if direction < 0 else "neutral"),
            "weight": weight,
            "reason": reason,
        })
        return direction * weight

    score = 0.0
    r = float(row["rsi14"])
    if r < 30:
        score += vote("RSI", +1, 1.5, f"RSI {r:.0f} — oversold, mean-reversion setup")
    elif r > 70:
        score += vote("RSI", -1, 1.5, f"RSI {r:.0f} — overbought, pullback risk")
    else:
        score += vote("RSI", 0, 0, f"RSI {r:.0f} — neutral zone")

    if row["macd_cross"] > 0 and row["macd_hist"] > 0:
        score += vote("MACD", +1, 1.0, "MACD above signal line — bullish momentum")
    elif row["macd_cross"] < 0 and row["macd_hist"] < 0:
        score += vote("MACD", -1, 1.0, "MACD below signal line — bearish momentum")
    else:
        score += vote("MACD", 0, 0, "MACD flat / crossing")

    if row["Close"] > row["sma50"] > row["sma200"]:
        score += vote("Trend", +1, 1.5, "Price > 50DMA > 200DMA — established uptrend")
    elif row["Close"] < row["sma50"] < row["sma200"]:
        score += vote("Trend", -1, 1.5, "Price < 50DMA < 200DMA — established downtrend")
    else:
        score += vote("Trend", 0, 0, "Mixed moving-average structure")

    b = float(row["boll_pctb"])
    if b < 0.05:
        score += vote("Bollinger", +1, 0.75, "At/below lower band — stretched down")
    elif b > 0.95:
        score += vote("Bollinger", -1, 0.75, "At/above upper band — stretched up")
    else:
        score += vote("Bollinger", 0, 0, "Inside bands")

    vz = float(row["vol_z"]) if pd.notna(row["vol_z"]) else 0.0
    ret1 = float(row["ret_1d"]) if pd.notna(row["ret_1d"]) else 0.0
    if vz > 1.5 and ret1 > 0:
        score += vote("Volume", +1, 0.75, "Volume surge on an up day — accumulation")
    elif vz > 1.5 and ret1 < 0:
        score += vote("Volume", -1, 0.75, "Volume surge on a down day — distribution")
    else:
        score += vote("Volume", 0, 0, "Volume near average")

    if score >= 2.0:
        signal = "BUY"
    elif score <= -2.0:
        signal = "SELL"
    else:
        signal = "HOLD"

    return {"signal": signal, "score": round(score, 2), "votes": votes}
