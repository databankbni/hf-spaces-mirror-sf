"""Gold (XAU/USD) OHLCV fetch from Twelve Data API.

Twelve Data free tier: 800 calls/day, 8 calls/min.
Docs: https://twelvedata.com/docs#time-series
"""
from __future__ import annotations
import os, json, time, calendar, urllib.request, urllib.parse
from typing import List, Dict

API_KEY = os.environ.get("TWELVE_DATA_API_KEY", "06c27906de694a0e8a09966f9f69de87")
BASE = "https://api.twelvedata.com"
UA = {"User-Agent": "Mozilla/5.0"}

# ── API 用量計數器 (每日 UTC 0 時重設) ───────────────────────────
FREE_DAILY_LIMIT = 800
_USAGE = {"date": time.strftime("%Y-%m-%d", time.gmtime()), "count": 0}


def _bump_usage() -> None:
    today = time.strftime("%Y-%m-%d", time.gmtime())
    if _USAGE["date"] != today:
        _USAGE["date"] = today
        _USAGE["count"] = 0
    _USAGE["count"] += 1


def usage() -> Dict:
    today = time.strftime("%Y-%m-%d", time.gmtime())
    if _USAGE["date"] != today:
        _USAGE["date"] = today
        _USAGE["count"] = 0
    used = _USAGE["count"]
    return {
        "used": used,
        "limit": FREE_DAILY_LIMIT,
        "remaining": max(0, FREE_DAILY_LIMIT - used),
        "date": today,
    }

# our interval -> Twelve Data interval string
TD_INTERVAL = {
    "1m": "1min",
    "5m": "5min",
    "15m": "15min",
    "30m": "30min",
    "1h": "1h",
    "4h": "4h",
    "1d": "1day",
}
# how many candles to pull per interval (max 5000 on free)
OUTPUTSIZE = {
    "1m": 500,
    "5m": 500,
    "15m": 500,
    "30m": 500,
    "1h": 500,
    "4h": 400,
    "1d": 730,
}

# default symbol uses Twelve Data forex notation
DEFAULT_SYMBOL = "XAU/USD"

# tiny in-process cache to stay under the 8 calls/min rate limit
_CACHE: Dict[str, tuple] = {}
_CACHE_TTL = 50  # seconds


def _normalize_symbol(symbol: str) -> str:
    """Map legacy Yahoo-style tickers to Twelve Data notation."""
    if not symbol:
        return DEFAULT_SYMBOL
    s = symbol.strip().upper()
    legacy = {
        "GC=F": "XAU/USD",
        "XAUUSD": "XAU/USD",
        "XAU": "XAU/USD",
        "GOLD": "XAU/USD",
    }
    return legacy.get(s, symbol)


def _http_get(path: str, params: Dict) -> Dict:
    params = {**params, "apikey": API_KEY}
    url = f"{BASE}/{path}?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=UA)
    _bump_usage()
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.load(r)


def _fetch_raw(symbol: str, interval: str) -> List[Dict]:
    sym = _normalize_symbol(symbol)
    td_int = TD_INTERVAL[interval]
    size = OUTPUTSIZE[interval]
    ck = f"{sym}|{td_int}|{size}"
    now = time.time()
    if ck in _CACHE and now - _CACHE[ck][0] < _CACHE_TTL:
        return _CACHE[ck][1]

    data = _http_get("time_series", {
        "symbol": sym,
        "interval": td_int,
        "outputsize": size,
        "order": "ASC",
        "timezone": "UTC",
    })
    if data.get("status") == "error" or "values" not in data:
        raise RuntimeError(data.get("message", f"Twelve Data error for {sym} {td_int}"))

    out = []
    for v in data["values"]:
        try:
            o = float(v["open"]); h = float(v["high"])
            l = float(v["low"]);  c = float(v["close"])
        except (KeyError, ValueError, TypeError):
            continue
        vol = v.get("volume")
        try:
            vol = float(vol) if vol not in (None, "", "0") else 0.0
        except (ValueError, TypeError):
            vol = 0.0
        # epoch seconds from "YYYY-MM-DD HH:MM:SS" (UTC, matches timezone param)
        ts = calendar.timegm(time.strptime(v["datetime"][:19], "%Y-%m-%d %H:%M:%S")) \
            if len(v["datetime"]) > 10 else \
            calendar.timegm(time.strptime(v["datetime"], "%Y-%m-%d"))
        out.append({"t": ts, "o": o, "h": h, "l": l, "c": c, "v": vol})

    # --- drop weekend candles: gold (XAU/USD) does not trade Sat/Sun ---
    # The forex week runs Sun 22:00 UTC -> Fri 22:00 UTC. Twelve Data can return
    # flat/duplicate weekend rows that distort MAs, ATR, swings and chart
    # continuity, so we exclude any candle whose UTC weekday is Sat(5) or Sun(6).
    out = [c for c in out if time.gmtime(c["t"]).tm_wday < 5]

    _CACHE[ck] = (now, out)
    return out


def fetch(symbol: str = DEFAULT_SYMBOL, interval: str = "1h") -> List[Dict]:
    if interval not in TD_INTERVAL:
        interval = "1h"
    return _fetch_raw(symbol, interval)


def meta_price(symbol: str = DEFAULT_SYMBOL) -> Dict:
    sym = _normalize_symbol(symbol)
    price = prev_close = day_high = day_low = None
    ts = None
    # /quote gives day OHLC + previous close in one call
    try:
        q = _http_get("quote", {"symbol": sym, "timezone": "UTC"})
        if q.get("status") != "error":
            def _f(x):
                try:
                    return float(x)
                except (TypeError, ValueError):
                    return None
            price = _f(q.get("close"))
            prev_close = _f(q.get("previous_close"))
            day_high = _f(q.get("high"))
            day_low = _f(q.get("low"))
            ts = q.get("timestamp")
    except Exception:
        pass
    # /price gives the freshest real-time tick; prefer it for "price"
    try:
        p = _http_get("price", {"symbol": sym})
        rt = p.get("price")
        if rt is not None:
            price = float(rt)
    except Exception:
        pass
    return {
        "price": price,
        "prev_close": prev_close,
        "day_high": day_high,
        "day_low": day_low,
        "symbol": sym,
        "currency": "USD",
        "ts": ts,
    }











