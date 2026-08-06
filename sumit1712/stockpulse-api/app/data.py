"""Data layer — fetches NSE/BSE OHLCV data via Yahoo Finance.

NSE tickers => SYMBOL.NS   (e.g. RELIANCE.NS)
BSE tickers => SYMBOL.BO   (e.g. RELIANCE.BO)
"""
import time
import pandas as pd
import yfinance as yf
from curl_cffi import requests as cffi_requests

_CACHE: dict[str, tuple[float, pd.DataFrame]] = {}
CACHE_TTL = 60 * 15  # 15 minutes

# Yahoo aggressively rate-limits plain requests. A curl_cffi session that
# impersonates a real browser (TLS + HTTP2 fingerprint) is throttled far less.
# Reuse a single session process-wide so cookies/crumb are shared.
_SESSION = cffi_requests.Session(impersonate="chrome")


def _ticker(ysym: str) -> yf.Ticker:
    return yf.Ticker(ysym, session=_SESSION)


def _with_retry(fn, *, attempts: int = 3, base_delay: float = 1.5):
    """Call fn() with exponential backoff on transient rate-limit errors."""
    last_exc = None
    for i in range(attempts):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001 - retry any transient fetch failure
            last_exc = e
            if i < attempts - 1:
                time.sleep(base_delay * (2**i))
    raise last_exc


# Yahoo exchange codes -> the suffix / label this app uses.
_EXCHANGE_MAP = {"NSI": "NSE", "BSE": "BSE"}


def search_symbols(query: str, limit: int = 8) -> list[dict]:
    """Search Yahoo for NSE/BSE equities matching `query`.

    Returns [{symbol, exchange, name, yahoo_symbol}] — bare symbol (no suffix)
    plus the resolved exchange, so the client never has to guess NSE vs BSE.
    """
    query = query.strip()
    if not query:
        return []

    def _do():
        resp = _SESSION.get(
            "https://query2.finance.yahoo.com/v1/finance/search",
            params={"q": query, "quotesCount": 20, "newsCount": 0},
            timeout=8,
        )
        resp.raise_for_status()
        return resp.json()

    data = _with_retry(_do)
    out: list[dict] = []
    seen: set[str] = set()
    for q in data.get("quotes", []):
        ysym = q.get("symbol", "")
        exch = _EXCHANGE_MAP.get(q.get("exchange"))
        if not exch or q.get("quoteType") != "EQUITY":
            continue
        if not (ysym.endswith(".NS") or ysym.endswith(".BO")):
            continue
        bare = ysym.rsplit(".", 1)[0]
        # Skip opaque Yahoo fund codes (e.g. 0P0000NQJX) that slip through.
        if not any(c.isalpha() for c in bare[:2]):
            continue
        if ysym in seen:
            continue
        seen.add(ysym)
        out.append({
            "symbol": bare,
            "exchange": exch,
            "name": q.get("shortname") or q.get("longname") or bare,
            "yahoo_symbol": ysym,
        })
        if len(out) >= limit:
            break
    return out


def yahoo_symbol(symbol: str, exchange: str) -> str:
    symbol = symbol.strip().upper()
    if symbol.endswith(".NS") or symbol.endswith(".BO"):
        return symbol
    suffix = ".NS" if exchange.upper() == "NSE" else ".BO"
    return symbol + suffix


def fetch_history(symbol: str, exchange: str, period: str = "3y") -> pd.DataFrame:
    """Fetch daily OHLCV. Raises ValueError if the ticker has no data."""
    ysym = yahoo_symbol(symbol, exchange)
    key = f"{ysym}:{period}"
    now = time.time()

    if key in _CACHE and now - _CACHE[key][0] < CACHE_TTL:
        return _CACHE[key][1].copy()

    df = _with_retry(
        lambda: _ticker(ysym).history(period=period, interval="1d", auto_adjust=True)
    )
    if df is None or df.empty or len(df) < 260:
        raise ValueError(
            f"No (or insufficient) data for {ysym}. "
            "Check the symbol, or the stock may be too newly listed."
        )
    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
    df.index = pd.to_datetime(df.index).tz_localize(None)
    _CACHE[key] = (now, df.copy())
    return df


def fetch_quote_meta(symbol: str, exchange: str) -> dict:
    """Light metadata (name, currency). Best-effort — never blocks predictions."""
    ysym = yahoo_symbol(symbol, exchange)
    try:
        info = _ticker(ysym).fast_info
        return {
            "currency": getattr(info, "currency", "INR") or "INR",
            "year_high": float(getattr(info, "year_high", 0) or 0),
            "year_low": float(getattr(info, "year_low", 0) or 0),
        }
    except Exception:
        return {"currency": "INR", "year_high": 0, "year_low": 0}
