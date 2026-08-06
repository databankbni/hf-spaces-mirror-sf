"""Technical indicators, implemented in pure pandas/numpy."""
import numpy as np
import pandas as pd


def rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    return (100 - 100 / (1 + rs)).fillna(50)


def macd(close: pd.Series, fast=12, slow=26, signal=9):
    ema_fast = close.ewm(span=fast, adjust=False).mean()
    ema_slow = close.ewm(span=slow, adjust=False).mean()
    macd_line = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal, adjust=False).mean()
    return macd_line, signal_line, macd_line - signal_line


def bollinger_pct_b(close: pd.Series, period: int = 20, num_std: float = 2.0) -> pd.Series:
    sma = close.rolling(period).mean()
    std = close.rolling(period).std()
    upper, lower = sma + num_std * std, sma - num_std * std
    return ((close - lower) / (upper - lower).replace(0, np.nan)).clip(-0.5, 1.5)


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    close, vol = out["Close"], out["Volume"]

    out["rsi14"] = rsi(close)
    macd_line, signal_line, hist = macd(close)
    out["macd_hist"] = hist
    out["macd_cross"] = np.sign(macd_line - signal_line)
    out["sma20"] = close.rolling(20).mean()
    out["sma50"] = close.rolling(50).mean()
    out["sma200"] = close.rolling(200).mean()
    out["close_sma20"] = close / out["sma20"] - 1
    out["sma20_sma50"] = out["sma20"] / out["sma50"] - 1
    out["close_sma200"] = close / out["sma200"] - 1
    out["boll_pctb"] = bollinger_pct_b(close)
    out["vol_z"] = (vol - vol.rolling(20).mean()) / vol.rolling(20).std().replace(0, np.nan)
    out["volatility20"] = close.pct_change().rolling(20).std()

    for lag in (1, 2, 3, 5, 10):
        out[f"ret_{lag}d"] = close.pct_change(lag)

    out["dow"] = out.index.dayofweek
    return out


FEATURE_COLS = [
    "rsi14", "macd_hist", "macd_cross", "close_sma20", "sma20_sma50",
    "close_sma200", "boll_pctb", "vol_z", "volatility20",
    "ret_1d", "ret_2d", "ret_3d", "ret_5d", "ret_10d", "dow",
]
