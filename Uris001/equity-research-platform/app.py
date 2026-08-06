# =============================================================================
#  AI-Powered Equity Research Platform — single-file deployment bundle
#  Author  : Uri Sivan · Reichman University · Intro to Data Science
#  Dataset : Uris001/equity-research-dataset
#
#  ⚠️  GENERATED FILE — do not edit by hand.
#  Built by build_single_file.py from the modular sources (config.py,
#  market_data.py, scoring.py, pairs.py, scenarios.py, universe.py, peers.py,
#  llm.py, documents.py, plots.py, ui.py), which are the source of truth and
#  carry the unit-test suite (tests/test_logic.py, 26 tests).
#
#  Launch contract: running this file serves the Gradio app on 0.0.0.0:7860.
# =============================================================================


# ═════════════════════════════════════════════════════════════════════════════
# ══ module: config.py
# ═════════════════════════════════════════════════════════════════════════════

# =============================================================================
#  AI-Powered Equity Research Platform — configuration & constants
#  Author  : Uri Sivan · Reichman University · Intro to Data Science
#  All environment secrets (HF_TOKEN, FINNHUB_KEY) are read here and ONLY here,
#  and are never logged or interpolated into user-visible strings.
# =============================================================================
import os

import numpy as np

SEED = 42
np.random.seed(SEED)  # module-level RNG; local code paths use default_rng(SEED)

DATASET_REPO    = "Uris001/equity-research-dataset"        # v2: 10k notes, 200 tickers
TEXT_MODEL      = "sentence-transformers/all-mpnet-base-v2"
GEN_MODEL       = "mistralai/Mistral-7B-Instruct-v0.2"     # the ONLY generation model (HF Inference API)
FINBERT_MODEL   = "ProsusAI/finbert"

TEXT_INDEX_FILE   = "faiss_ticker_index_v2.index"
TEXT_MAPPING_FILE = "faiss_ticker_mapping_v2.pkl"
SCENARIO_MODEL_FILE = "price_scenario_model.joblib"
SENTIMENT_CLF_FILE  = "sentiment_clf.joblib"

HF_TOKEN    = os.environ.get("HF_TOKEN", "")
FINNHUB_KEY = os.environ.get("FINNHUB_KEY", "")

TOP_K_DEFAULT = 5

# Cross-sectional factor model (Value / Quality / Momentum) — (column, sign).
# sign = +1 → higher is better, −1 → lower is better. Columns are the dataset's
# SYNTHETIC fundamentals (disclosed in the UI); the ranking machinery is real.
FACTOR_DEFS = {
    "Value":    [("pe_ratio_ntm", -1), ("ev_ebitda", -1)],
    "Quality":  [("gross_margin_pct", +1), ("free_cash_flow_yield_pct", +1),
                 ("analyst_consensus_score", +1), ("debt_to_equity", -1)],
    "Momentum": [("price_52w_position", +1), ("implied_upside_pct", +1),
                 ("revenue_growth_yoy_pct", +1)],
}
FACTOR_INPUT_COLS = sorted({c for cols in FACTOR_DEFS.values() for c, _ in cols})

# Tickers whose profitability metrics are structurally NaN (pre-revenue / pre-profit)
PRE_PROFIT_TICKERS = {"IONQ", "RGTI", "QUBT", "RKLB", "ACHR", "JOBY", "BBAI", "SOUN"}

# Seed sector map for live-fetchable bellwethers; extended at startup with the
# dataset's real per-ticker sectors (covers all 200 universe names).
SECTOR_MAP = {
    "AAPL": "Technology", "AMD": "Technology", "GOOGL": "Technology", "IBM": "Technology",
    "INTC": "Technology", "META": "Technology", "MSFT": "Technology", "NVDA": "Technology",
    "CRM": "Technology", "TSLA": "Technology",
    "JPM": "Finance", "GS": "Finance", "MS": "Finance", "BAC": "Finance", "WFC": "Finance",
    "JNJ": "Healthcare", "MRK": "Healthcare", "PFE": "Healthcare", "UNH": "Healthcare",
    "ABBV": "Healthcare",
    "XOM": "Energy", "CVX": "Energy", "COP": "Energy", "EOG": "Energy", "SLB": "Energy",
    "AMZN": "Consumer", "WMT": "Consumer", "MCD": "Consumer", "HD": "Consumer",
    "GE": "Industrial", "CAT": "Industrial", "HON": "Industrial", "MMM": "Industrial",
    "BA": "Industrial", "NOC": "Industrial", "LHX": "Industrial",
    "IONQ": "Quantum", "QBTS": "Quantum", "QUBT": "Quantum", "RGTI": "Quantum",
    "ASTS": "Space", "RKLB": "Space", "SPCE": "Space",
}

SECTOR_COLORS = {
    # 10 GICS sectors used by the dataset (names must match exactly for filters/colors)
    "Technology": "#2196F3", "Financial Services": "#4CAF50", "Healthcare": "#F44336",
    "Industrials": "#795548", "Energy": "#FF9800", "Materials": "#607D8B",
    "Consumer Cyclical": "#9C27B0", "Consumer Defensive": "#3F51B5",
    "Communication Services": "#00BCD4", "ETF": "#9E9E9E",
    # thematic / live off-universe fallbacks (yfinance may report these)
    "Finance": "#4CAF50", "Consumer": "#9C27B0", "Industrial": "#795548",
    "Space": "#26C6DA", "Quantum": "#E91E63", "Unknown": "#888888",
}

# Curated live-fetchable bellwethers — the candidate pool for the live peer index.
DEMO_TICKERS = sorted(SECTOR_MAP.keys())


# ═════════════════════════════════════════════════════════════════════════════
# ══ module: market_data.py
# ═════════════════════════════════════════════════════════════════════════════

# =============================================================================
#  Live market-data layer — yfinance (primary) + Finnhub (fundamentals fallback)
#
#  Every network call in the app funnels through this module so caching,
#  rate-limit handling and degraded-mode behaviour live in one place.
#  Provenance: everything returned here is LIVE data (never the synthetic corpus).
# =============================================================================
import math

import numpy as np
import pandas as pd
import yfinance as yf


# Yahoo's quoteSummary endpoint (.info) is frequently blocked/rate-limited from
# cloud IPs (e.g. HF Spaces) → empty .info → all-N/A dossiers. A browser-
# impersonating curl_cffi session unblocks it far more reliably. History uses a
# different endpoint and works without it, so we degrade gracefully.
try:
    from curl_cffi import requests as _curl_requests
    _YF_SESSION = _curl_requests.Session(impersonate="chrome")
    print("[startup] yfinance using curl_cffi (chrome impersonation) session.")
except Exception:
    _YF_SESSION = None


def _yf_ticker(symbol: str):
    """yf.Ticker bound to the impersonating session when available."""
    if _YF_SESSION is not None:
        try:
            return yf.Ticker(symbol, session=_YF_SESSION)
        except TypeError:
            pass
    return yf.Ticker(symbol)


# ── Session-scoped caches ─────────────────────────────────────────────────────
_hist_cache: dict = {}     # (ticker, period) → Close-price Series (or None)
_info_cache: dict = {}     # ticker → successful .info dict
_finnhub_cache: dict = {}
_finnhub_info_cache: dict = {}


def price_history(ticker: str, period: str = "1y", full: bool = False):
    """Cached price history. Returns the Close Series (default) or the full OHLCV
    DataFrame (`full=True`); None when the fetch fails or comes back empty.
    Pairs/scenario tabs hit multiple 2y histories per request — the cache means
    each (ticker, period) is fetched at most once per session."""
    key = (ticker.upper(), period)
    if key not in _hist_cache:
        try:
            h = _yf_ticker(key[0]).history(period=period, auto_adjust=True)
            if isinstance(h.columns, pd.MultiIndex):
                h.columns = h.columns.get_level_values(0)
            _hist_cache[key] = h.dropna(how="all") if (h is not None and len(h)) else None
        except Exception:
            _hist_cache[key] = None
    h = _hist_cache[key]
    if h is None or h.empty:
        return None
    if full:
        return h
    close = h["Close"]
    return close.iloc[:, 0] if isinstance(close, pd.DataFrame) else close


def spy_close(period: str = "1y"):
    """Cached SPY closing-price series (for beta computation)."""
    return price_history("SPY", period)


def safe_yf_info(ticker_obj) -> dict:
    """Return .info dict, robust to Yahoo's intermittent rate-limiting.
    One fast attempt each via .info and .get_info() (retrying a rate-limited IP
    is futile and slow — the Finnhub fallback is what makes fundamentals
    reliable). Any success is cached for the session."""
    sym = getattr(ticker_obj, "ticker", None)
    if sym and sym in _info_cache:
        return _info_cache[sym]
    info = {}
    for getter in ("info", "get_info"):
        try:
            got = (ticker_obj.get_info() if getter == "get_info" else ticker_obj.info) or {}
        except Exception:
            got = {}
        if got and len(got) > 5:
            info = got
            break
    if sym and info:
        _info_cache[sym] = info
    return info


# ── Finnhub fallback (free tier) ──────────────────────────────────────────────

def _finnhub_get(path: str) -> dict:
    """Single Finnhub GET. The token is appended here and never logged."""
    import urllib.request, json as _json
    url = f"https://finnhub.io/api/v1/{path}&token={FINNHUB_KEY}"
    with urllib.request.urlopen(url, timeout=5) as r:
        return _json.loads(r.read().decode()) or {}


def finnhub_fundamentals(ticker: str) -> dict:
    """Core fundamentals from Finnhub, converted to yfinance's units
    (fractions / absolute $). {} when FINNHUB_KEY is unset or on any error."""
    if not FINNHUB_KEY:
        return {}
    if ticker in _finnhub_cache:
        return _finnhub_cache[ticker]
    out = {}
    try:
        m = (_finnhub_get(f"stock/metric?symbol={ticker}&metric=all")).get("metric", {}) or {}

        def _pct(v):
            try: return float(v) / 100.0
            except (TypeError, ValueError): return np.nan

        def _num(v):
            try: return float(v)
            except (TypeError, ValueError): return np.nan

        mc = _num(m.get("marketCapitalization"))
        candidate = {
            "roe":                _pct(m.get("roeTTM")),
            "roa":                _pct(m.get("roaTTM")),
            "net_margin":         _pct(m.get("netProfitMarginTTM")),
            "revenue_growth_yoy": _pct(m.get("revenueGrowthTTMYoy")),
            "pe_ratio":           _num(m.get("peTTM")),
            "ps_ratio":           _num(m.get("psTTM")),
            "pb_ratio":           _num(m.get("pbAnnual")),
            "beta":               _num(m.get("beta")),
            "market_cap":         mc * 1e6 if not np.isnan(mc) else np.nan,
        }
        out = {k: v for k, v in candidate.items()
               if not (isinstance(v, float) and np.isnan(v))}
    except Exception:
        out = {}
    _finnhub_cache[ticker] = out
    return out


def finnhub_info(ticker: str) -> dict:
    """Rich yfinance-style info dict from Finnhub (metrics + price targets +
    recommendation + profile) — the Analyst Terminal's fallback when Yahoo's
    .info is blocked. Cached per ticker; {} without a key."""
    if not FINNHUB_KEY:
        return {}
    if ticker in _finnhub_info_cache:
        return _finnhub_info_cache[ticker]
    out = {}
    try:
        def P(v):
            try: return float(v) / 100.0
            except (TypeError, ValueError): return None

        def N(v):
            try: return float(v)
            except (TypeError, ValueError): return None

        m = (_finnhub_get(f"stock/metric?symbol={ticker}&metric=all")).get("metric", {}) or {}
        mc = N(m.get("marketCapitalization"))
        mapping = {
            "trailingPE": N(m.get("peTTM")), "forwardPE": N(m.get("forwardPE")),
            "priceToSalesTrailing12Months": N(m.get("psTTM")), "priceToBook": N(m.get("pbAnnual")),
            "trailingPegRatio": N(m.get("pegTTM")),
            "marketCap": mc * 1e6 if mc is not None else None,
            "grossMargins": P(m.get("grossMarginTTM") or m.get("grossMarginAnnual")),
            "operatingMargins": P(m.get("operatingMarginTTM") or m.get("operatingMarginAnnual")),
            "ebitdaMargins": P(m.get("ebitdaMarginTTM") or m.get("ebitdaMarginAnnual")),
            "profitMargins": P(m.get("netProfitMarginTTM") or m.get("netProfitMarginAnnual")),
            "returnOnEquity": P(m.get("roeTTM") or m.get("roeRfy")),
            "returnOnAssets": P(m.get("roaTTM") or m.get("roaRfy")),
            "revenueGrowth": P(m.get("revenueGrowthTTMYoy")),
            "earningsGrowth": P(m.get("epsGrowthTTMYoy")),
            "earningsQuarterlyGrowth": P(m.get("epsGrowthQuarterlyYoy")),
            "revenuePerShare": N(m.get("revenuePerShareTTM")),
            "trailingEps": N(m.get("epsTTM")), "bookValue": N(m.get("bookValuePerShareAnnual")),
            "dividendYield": P(m.get("currentDividendYieldTTM")),
            "dividendRate": N(m.get("dividendPerShareTTM")), "payoutRatio": P(m.get("payoutRatioTTM")),
            "currentRatio": N(m.get("currentRatioAnnual") or m.get("currentRatioQuarterly")),
            "quickRatio": N(m.get("quickRatioAnnual") or m.get("quickRatioQuarterly")),
            "debtToEquity": N(m.get("totalDebt/totalEquityAnnual") or m.get("totalDebt/totalEquityQuarterly")),
            "beta": N(m.get("beta")),
            "fiftyTwoWeekHigh": N(m.get("52WeekHigh")), "fiftyTwoWeekLow": N(m.get("52WeekLow")),
        }
        out = {k: v for k, v in mapping.items() if v is not None}

        try:  # analyst price targets
            pt = _finnhub_get(f"stock/price-target?symbol={ticker}")
            for src, dst in (("targetMean", "targetMeanPrice"),
                             ("targetHigh", "targetHighPrice"), ("targetLow", "targetLowPrice")):
                v = N(pt.get(src))
                if v:
                    out[dst] = v
        except Exception:
            pass

        try:  # analyst recommendation (latest period)
            rec = _finnhub_get(f"stock/recommendation?symbol={ticker}")
            if isinstance(rec, list) and rec:
                r0 = rec[0]
                sb = N(r0.get("strongBuy")) or 0; b = N(r0.get("buy")) or 0
                holds = N(r0.get("hold")) or 0
                sl = N(r0.get("sell")) or 0; ss = N(r0.get("strongSell")) or 0
                buys, sells = sb + b, sl + ss
                tot = buys + holds + sells
                if tot:
                    out["numberOfAnalystOpinions"] = int(tot)
                    out["recommendationMean"] = (1*sb + 2*b + 3*holds + 4*sl + 5*ss) / tot
                    out["recommendationKey"] = ("buy" if buys > max(holds, sells)
                                                else "sell" if sells > max(holds, buys) else "hold")
        except Exception:
            pass

        try:  # company profile (name / sector)
            prof = _finnhub_get(f"stock/profile2?symbol={ticker}")
            if prof.get("name"):
                out["longName"] = prof["name"]
            if prof.get("finnhubIndustry"):
                out["sector"] = prof["finnhubIndustry"]
        except Exception:
            pass
    except Exception:
        out = {}
    _finnhub_info_cache[ticker] = out
    return out


# ── Full live snapshot for the Analyze tab ────────────────────────────────────

def fetch_live_data(ticker: str, period: str = "6mo") -> dict:
    """Live market + fundamental snapshot for any public ticker.

    Returns price/returns, technical indicators (RSI, MACD, Bollinger, ATR,
    volume ratio, beta vs SPY), fundamentals (yfinance → Finnhub fallback) and
    a `market_signal_score` in [-1, +1] built from analyst consensus
    (target-price premium + recommendation mean). 3-month momentum is used
    ONLY when no analyst signal exists — it is already part of the technical
    score, so blending it in unconditionally would double-count it.
    """
    ticker = ticker.upper().strip()
    result = {
        "ticker": ticker,
        "sector": SECTOR_MAP.get(ticker, "Unknown"),
        "in_universe": ticker in SECTOR_MAP,
        "is_pre_profit": ticker in PRE_PROFIT_TICKERS,
        "error": None,
    }

    try:
        yf_obj = _yf_ticker(ticker)
        info   = safe_yf_info(yf_obj)
        hist   = price_history(ticker, period, full=True)

        if hist is None or len(hist) < 20:
            result["error"] = f"Insufficient price history for {ticker}."
            return result

        close  = hist["Close"]
        volume = hist["Volume"]
        result["history"] = hist

        # ── Price & returns ──────────────────────────────────────────────────
        result["price"]          = float(close.iloc[-1])
        result["price_52w_high"] = float(close.rolling(252, min_periods=1).max().iloc[-1])
        result["price_52w_low"]  = float(close.rolling(252, min_periods=1).min().iloc[-1])
        result["market_cap"]     = info.get("marketCap", np.nan)

        def safe_return(n):
            if len(close) >= n:
                return float((close.iloc[-1] / close.iloc[-n] - 1) * 100)
            return np.nan

        result["pct_change_1m"] = safe_return(21)
        result["pct_change_3m"] = safe_return(63)
        result["pct_change_6m"] = safe_return(126)

        # ── RSI-14 ───────────────────────────────────────────────────────────
        delta = close.diff()
        gain  = delta.clip(lower=0).rolling(14).mean()
        loss  = (-delta.clip(upper=0)).rolling(14).mean()
        rs    = gain / (loss + 1e-10)
        result["rsi_14"] = float((100 - 100 / (1 + rs)).iloc[-1])

        # ── MACD (12/26/9 EMA) ───────────────────────────────────────────────
        ema12  = close.ewm(span=12, adjust=False).mean()
        ema26  = close.ewm(span=26, adjust=False).mean()
        macd   = ema12 - ema26
        signal = macd.ewm(span=9, adjust=False).mean()
        result["macd"]        = float(macd.iloc[-1])
        result["macd_signal"] = float(signal.iloc[-1])
        result["macd_diff"]   = float((macd - signal).iloc[-1])

        # ── Bollinger Bands (20, 2σ) ─────────────────────────────────────────
        sma20 = close.rolling(20).mean()
        std20 = close.rolling(20).std()
        bb_up = sma20 + 2 * std20
        bb_lo = sma20 - 2 * std20
        result["bb_upper"] = float(bb_up.iloc[-1])
        result["bb_lower"] = float(bb_lo.iloc[-1])
        bb_range = (bb_up - bb_lo).iloc[-1]
        result["bb_pct_b"] = float((close.iloc[-1] - bb_lo.iloc[-1]) / (bb_range + 1e-10))

        # ── Volume ratio (5-day avg / 20-day avg) ────────────────────────────
        vol_5  = float(volume.rolling(5).mean().iloc[-1])
        vol_20 = float(volume.rolling(20).mean().iloc[-1])
        result["volume_ratio"] = vol_5 / (vol_20 + 1e-10)

        # ── ATR-14 ───────────────────────────────────────────────────────────
        high, low = hist["High"], hist["Low"]
        tr = pd.concat([
            high - low,
            (high - close.shift()).abs(),
            (low - close.shift()).abs(),
        ], axis=1).max(axis=1)
        result["atr_14"] = float(tr.rolling(14).mean().iloc[-1])

        # ── Beta (vs SPY over the same window) ───────────────────────────────
        try:
            spy = spy_close(period)
            if spy is not None and len(spy):
                aligned = pd.concat([close.pct_change(), spy.pct_change()],
                                    axis=1, join="inner").dropna()
                aligned.columns = ["stock", "spy"]
                var = aligned["spy"].var()
                result["beta"] = (float(aligned["stock"].cov(aligned["spy"]) / var)
                                  if var else info.get("beta", np.nan))
            else:
                result["beta"] = info.get("beta", np.nan)
        except Exception:
            result["beta"] = info.get("beta", np.nan)

        # ── Fundamentals from yfinance info ──────────────────────────────────
        result["pe_ratio"]           = info.get("trailingPE",         np.nan)
        result["pb_ratio"]           = info.get("priceToBook",        np.nan)
        result["ps_ratio"]           = info.get("priceToSalesTrailing12Months", np.nan)
        result["ev_ebitda"]          = info.get("enterpriseToEbitda", np.nan)
        result["net_margin"]         = info.get("profitMargins",      np.nan)
        result["roe"]                = info.get("returnOnEquity",     np.nan)
        result["roa"]                = info.get("returnOnAssets",     np.nan)
        result["revenue_growth_yoy"] = info.get("revenueGrowth",      np.nan)
        result["debt_equity"]        = info.get("debtToEquity",       np.nan)
        result["company_name"]       = info.get("longName",           ticker)
        result["short_name"]         = info.get("shortName",          ticker)
        result["description"]        = info.get("longBusinessSummary", "N/A")

        # ── Finnhub fallback when yfinance .info is empty ────────────────────
        def _missing(k):
            v = result.get(k)
            return v is None or (isinstance(v, float) and np.isnan(v))

        if any(_missing(k) for k in ("roe", "net_margin", "pe_ratio", "revenue_growth_yoy")):
            for k, v in finnhub_fundamentals(ticker).items():
                if _missing(k):
                    result[k] = v

        # ── Market signal in [-1, +1]: analyst consensus, momentum fallback ──
        parts = []
        try:
            target = float(info.get("targetMeanPrice", np.nan))
            if target and not np.isnan(target) and not np.isnan(result["price"]):
                parts.append(max(-1.0, min(1.0,
                             (target - result["price"]) / (result["price"] + 1e-10) * 2)))
        except (TypeError, ValueError):
            pass
        try:
            rec = float(info.get("recommendationMean", np.nan))
            if rec and not np.isnan(rec):
                parts.append(max(-1.0, min(1.0, (3.0 - rec) / 2.0)))  # buy→+1, sell→−1
        except (TypeError, ValueError):
            pass
        signal_src = "analyst consensus"
        if not parts:  # no analyst coverage → momentum proxy (disclosed in UI)
            r3 = result.get("pct_change_3m", np.nan)
            if isinstance(r3, (int, float)) and not np.isnan(r3):
                parts.append(max(-1.0, min(1.0, r3 / 30.0)))
                signal_src = "3-month momentum (no analyst coverage)"
        result["market_signal_score"] = float(np.mean(parts)) if parts else 0.0
        result["market_signal_n"]     = len(parts)
        result["market_signal_src"]   = signal_src if parts else "none"

    except Exception as e:
        result["error"] = str(e)

    return result


# ── Analyst Terminal snapshot (layered-fallback dossier) ──────────────────────

def fetch_analyst_data(ticker: str) -> dict:
    """.info + fast_info + 1y history + news merged into one resilient view.

    Priority: history-derived < fast_info < .info; Finnhub fills residual gaps.
    Price/range/moving-average cards never go blank even when fundamentals are
    unavailable."""
    ticker = ticker.upper().strip()
    out = {"ticker": ticker, "error": None, "merged": {}, "history": None, "news": []}
    try:
        yo   = _yf_ticker(ticker)
        info = safe_yf_info(yo)
        hist = price_history(ticker, "1y", full=True)
        out["history"] = hist
        try:
            out["news"] = (yo.news or [])[:6]
        except Exception:
            out["news"] = []

        # Lowest-priority layer: everything derivable from price history
        derived = {}
        if hist is not None and not hist.empty:
            close, vol = hist["Close"], hist["Volume"]
            derived["currentPrice"]         = float(close.iloc[-1])
            derived["fiftyTwoWeekHigh"]     = float(close.max())
            derived["fiftyTwoWeekLow"]      = float(close.min())
            derived["fiftyDayAverage"]      = float(close.tail(50).mean())
            derived["twoHundredDayAverage"] = float(close.tail(200).mean())
            derived["averageVolume"]        = float(vol.tail(63).mean())
            try:
                spy = spy_close("1y")
                if spy is not None and len(spy):
                    a = pd.concat([close.pct_change(), spy.pct_change()], axis=1,
                                  join="inner").dropna()
                    a.columns = ["s", "m"]
                    if a["m"].var():
                        derived["beta"] = float(a["s"].cov(a["m"]) / a["m"].var())
            except Exception:
                pass

        # Middle layer: fast_info (chart-endpoint based — survives .info blocks)
        fast = {}
        try:
            f = yo.fast_info
            fmap = {
                "last_price": "currentPrice", "market_cap": "marketCap",
                "shares": "sharesOutstanding", "year_high": "fiftyTwoWeekHigh",
                "year_low": "fiftyTwoWeekLow", "fifty_day_average": "fiftyDayAverage",
                "two_hundred_day_average": "twoHundredDayAverage", "currency": "currency",
            }
            for fk, ik in fmap.items():
                v = getattr(f, fk, None)
                if v is not None:
                    fast[ik] = v
        except Exception:
            pass

        merged = dict(derived)
        merged.update(fast)
        merged.update({k: v for k, v in (info or {}).items() if v is not None})

        info_ok = bool(info and len(info) > 5)
        if not info_ok:
            fh = finnhub_info(ticker)
            for k, v in fh.items():
                if merged.get(k) is None:
                    merged[k] = v
            if any(k in fh for k in ("returnOnEquity", "trailingPE", "profitMargins")):
                info_ok = True

        # Derive absolute financials Finnhub's free feed omits, from ratios + shares
        def _mv(k):
            v = merged.get(k)
            return v if (v is not None and not (isinstance(v, float) and np.isnan(v))) else None
        rps, sh, eps = _mv("revenuePerShare"), _mv("sharesOutstanding"), _mv("trailingEps")
        if _mv("totalRevenue") is None and rps and sh:
            merged["totalRevenue"] = rps * sh
        if _mv("netIncomeToCommon") is None and eps and sh:
            merged["netIncomeToCommon"] = eps * sh
        if _mv("ebitda") is None and _mv("ebitdaMargins") and _mv("totalRevenue"):
            merged["ebitda"] = merged["ebitdaMargins"] * merged["totalRevenue"]
        if _mv("enterpriseValue") is None and _mv("marketCap") and (_mv("totalDebt") or _mv("totalCash")):
            merged["enterpriseValue"] = _mv("marketCap") + (_mv("totalDebt") or 0) - (_mv("totalCash") or 0)

        out["merged"]  = merged
        out["info_ok"] = info_ok

        if not merged and (hist is None or hist.empty):
            out["error"] = f"No data found for '{ticker}'. Check the symbol."
    except Exception as e:
        out["error"] = str(e)
    return out


def horizon_returns(hist) -> dict:
    """Multi-horizon trailing returns (%) from a price history DataFrame."""
    if hist is None or getattr(hist, "empty", True):
        return {}
    close = hist["Close"]
    last  = float(close.iloc[-1])

    def r(n):
        return (last / float(close.iloc[-1 - n]) - 1) * 100 if len(close) > n else None

    out = {"1W": r(5), "1M": r(21), "3M": r(63), "6M": r(126), "1Y": r(251)}
    try:
        yr  = close.index[-1].year
        ytd = close[close.index.year == yr]
        out["YTD"] = (last / float(ytd.iloc[0]) - 1) * 100 if len(ytd) > 1 else None
    except Exception:
        out["YTD"] = None
    return out


# ═════════════════════════════════════════════════════════════════════════════
# ══ module: scoring.py
# ═════════════════════════════════════════════════════════════════════════════

# =============================================================================
#  Composite scorecard — 40% technical · 40% fundamental · 20% market signal
#
#  This is an explicitly HEURISTIC scorecard: a transparent, rule-based rubric
#  (documented piecewise mappings), not a fitted or validated predictive model.
#  It is labelled that way in the UI, and its output bands are named
#  Attractive / Neutral / Weak — deliberately NOT buy/sell calls.
#  Pure functions over a data dict → fully unit-testable without network.
# =============================================================================
import numpy as np

BAND_HIGH = 65   # ≥ 65 → Attractive
BAND_LOW  = 40   # < 40 → Weak


def _nan_to(v, default):
    if v is None:
        return default
    try:
        v = float(v)
    except (TypeError, ValueError):
        return default
    return default if np.isnan(v) else v


def score_technical(data: dict) -> tuple[float, dict]:
    """Technical sub-score [0-100].
    Weights: RSI 30% | MACD 30% | BB%B 15% | Momentum 15% | Volume 10%.
    Contrarian RSI/Bollinger mapping: oversold scores high, overbought low."""
    details = {}
    scores  = {}

    rsi = _nan_to(data.get("rsi_14"), 50.0)
    if rsi < 30:
        s = 80 + (30 - rsi) / 30 * 20      # deeply oversold → contrarian high
    elif rsi < 45:
        s = 60 + (45 - rsi) / 15 * 20
    elif rsi < 55:
        s = 50
    elif rsi < 70:
        s = 50 - (rsi - 55) / 15 * 20
    else:
        s = 20 - (rsi - 70) / 30 * 20      # overbought → low
    scores["rsi"] = max(0.0, min(100.0, s))
    details["RSI-14"] = f"{rsi:.1f}"

    macd_diff = _nan_to(data.get("macd_diff"), 0.0)
    price = _nan_to(data.get("price"), 1.0) or 1.0
    macd_pct = macd_diff / price * 100
    scores["macd"] = max(0.0, min(100.0, 50 + macd_pct * 50))
    details["MACD diff"] = f"{macd_diff:+.4f}"

    bb = _nan_to(data.get("bb_pct_b"), 0.5)
    if bb < 0.0:
        s = 90
    elif bb < 0.2:
        s = 70 + (0.2 - bb) / 0.2 * 20
    elif bb < 0.5:
        s = 50 + (0.5 - bb) / 0.3 * 20
    elif bb < 0.8:
        s = 50 - (bb - 0.5) / 0.3 * 20
    else:
        s = 10
    scores["bb"] = max(0.0, min(100.0, s))
    details["BB %B"] = f"{bb:.2f}"

    # Momentum: recent 3M return net of half the 6M trend (rewards acceleration)
    r3 = _nan_to(data.get("pct_change_3m"), 0.0)
    r6 = _nan_to(data.get("pct_change_6m"), 0.0)
    mom = r3 - r6 / 2.0
    scores["momentum"] = max(0.0, min(100.0, 50 + mom * 2))
    details["3M Return"] = f"{r3:+.1f}%"

    vr = _nan_to(data.get("volume_ratio"), 1.0)
    scores["volume"] = max(0.0, min(100.0, 50 + (vr - 1.0) * 30))
    details["Volume Ratio"] = f"{vr:.2f}x"

    weights = {"rsi": 0.30, "macd": 0.30, "bb": 0.15, "momentum": 0.15, "volume": 0.10}
    total = sum(weights[k] * scores[k] for k in weights)
    return total, details


def score_fundamental_standard(data: dict) -> tuple[float, dict]:
    """Fundamental sub-score for profitable companies [0-100].
    Missing values fall back to neutral market-typical levels (documented)."""
    details = {}
    scores  = {}

    roe = _nan_to(data.get("roe"), 0.10)
    scores["roe"] = max(0.0, min(100.0, 50 + roe * 200))
    details["ROE"] = f"{roe:.1%}"

    nm = _nan_to(data.get("net_margin"), 0.05)
    scores["margin"] = max(0.0, min(100.0, 50 + nm * 300))
    details["Net Margin"] = f"{nm:.1%}"

    rg = _nan_to(data.get("revenue_growth_yoy"), 0.05)
    scores["growth"] = max(0.0, min(100.0, 50 + rg * 200))
    details["Rev Growth YoY"] = f"{rg:.1%}"

    pe = _nan_to(data.get("pe_ratio"), 25.0)
    if pe <= 0:
        pe = 25.0
    if pe < 10:
        s_pe = 85
    elif pe < 20:
        s_pe = 70
    elif pe < 30:
        s_pe = 55
    elif pe < 50:
        s_pe = 35
    else:
        s_pe = 15
    scores["pe"] = s_pe
    details["P/E"] = f"{pe:.1f}x"

    weights = {"roe": 0.30, "margin": 0.25, "growth": 0.25, "pe": 0.20}
    total = sum(weights[k] * scores[k] for k in weights)
    return total, details


def score_fundamental_preprofit(data: dict) -> tuple[float, dict]:
    """Fundamental sub-score for pre-profit companies [0-100] (growth-weighted:
    ROE/margins/P-E are structurally undefined for these names)."""
    details = {}
    scores  = {}

    rg = _nan_to(data.get("revenue_growth_yoy"), 0.20)
    scores["growth"] = max(0.0, min(100.0, 40 + rg * 250))
    details["Rev Growth YoY"] = f"{rg:.1%}"

    ps = _nan_to(data.get("ps_ratio"), 10.0)
    if ps <= 0:
        ps = 10.0
    if ps < 3:
        s_ps = 80
    elif ps < 10:
        s_ps = 60
    elif ps < 25:
        s_ps = 40
    else:
        s_ps = 20
    scores["ps"] = s_ps
    details["P/S"] = f"{ps:.1f}x"

    mc = _nan_to(data.get("market_cap"), 1e9)
    if mc <= 0:
        mc = 1e9
    mc_b = mc / 1e9
    if mc_b < 1:
        s_mc = 80
    elif mc_b < 5:
        s_mc = 65
    elif mc_b < 20:
        s_mc = 50
    else:
        s_mc = 35
    scores["mc"] = s_mc
    details["Market Cap"] = f"${mc_b:.2f}B"

    weights = {"growth": 0.55, "ps": 0.30, "mc": 0.15}
    total = sum(weights[k] * scores[k] for k in weights)
    return total, details


def compute_composite_score(data: dict) -> dict:
    """Composite scorecard: 40% technical + 40% fundamental + 20% market signal.
    Returns score [0-100], band label (Attractive/Neutral/Weak) and breakdowns.

    The market-signal pillar comes from `market_signal_score` (analyst target
    premium + recommendation mean; momentum only as a disclosed fallback) —
    see market_data.fetch_live_data."""
    tech_score, tech_details = score_technical(data)

    if data.get("is_pre_profit", False):
        fund_score, fund_details = score_fundamental_preprofit(data)
    else:
        fund_score, fund_details = score_fundamental_standard(data)

    raw_sig = _nan_to(data.get("market_signal_score"), 0.0)
    sig_score = (raw_sig + 1.0) / 2.0 * 100.0

    composite = 0.40 * tech_score + 0.40 * fund_score + 0.20 * sig_score

    if composite >= BAND_HIGH:
        signal, signal_color = "🟢 ATTRACTIVE", "green"
    elif composite >= BAND_LOW:
        signal, signal_color = "🟡 NEUTRAL", "orange"
    else:
        signal, signal_color = "🔴 WEAK", "red"

    return {
        "composite":    round(composite, 1),
        "technical":    round(tech_score, 1),
        "fundamental":  round(fund_score, 1),
        "market":       round(sig_score, 1),
        "market_src":   data.get("market_signal_src", "none"),
        "signal":       signal,
        "signal_color": signal_color,
        "tech_details": tech_details,
        "fund_details": fund_details,
        "is_pre_profit": data.get("is_pre_profit", False),
    }


# ═════════════════════════════════════════════════════════════════════════════
# ══ module: pairs.py
# ═════════════════════════════════════════════════════════════════════════════

# =============================================================================
#  Pairs trading (statistical arbitrage) — split-sample, look-ahead-free
#
#  v1 of this app computed the spread z-score from FULL-SAMPLE mean/std and a
#  full-sample OLS hedge ratio — so entry signals at time t used information
#  from the future (the classic backtest look-ahead). v2 fixes this:
#
#    · FORMATION window (first 60% of the sample): pair selection (Engle–
#      Granger ADF on the spread), hedge ratio β, and nothing else.
#    · TRADING window (remaining 40%): the reported backtest. Signals use a
#      ROLLING trailing z-score (window shifted by one bar → strictly causal),
#      positions execute on the NEXT bar, P&L is net of transaction costs.
#    · Headline stats are computed on the trading window ONLY — genuinely
#      out-of-sample relative to every fitted quantity.
#
#  Pure-numpy Engle–Granger residual ADF (lag-0, with constant), validated
#  against statsmodels.adfuller in tests/test_logic.py.
# =============================================================================
import numpy as np
import pandas as pd


COINT_CRIT   = -3.34   # MacKinnon 5% critical value, EG residual test, 2 variables
ROLL_Z_WIN   = 60      # trailing window for the causal z-score
FORM_FRAC    = 0.60    # fraction of the sample used as the formation window
MIN_OOS_BARS = 40


def adf_tstat(s) -> float:
    """Augmented Dickey–Fuller t-statistic (lag-0, with constant).
    Δsₜ = α + φ·sₜ₋₁ + ε ; returns the t-stat on φ. More negative ⇒ stronger
    evidence of stationarity (mean reversion). Used as the Engle–Granger
    residual test so statsmodels isn't needed at runtime."""
    s = np.asarray(s, dtype=float)
    s = s[np.isfinite(s)]
    if len(s) < 12:
        return 0.0
    ds, lag = np.diff(s), s[:-1]
    n = len(ds)
    X = np.column_stack([np.ones(n), lag])
    try:
        beta, *_ = np.linalg.lstsq(X, ds, rcond=None)
        resid = ds - X @ beta
        sigma2 = (resid @ resid) / max(1, n - 2)
        se_phi = np.sqrt(sigma2 * np.linalg.inv(X.T @ X)[1, 1])
        return float(beta[1] / (se_phi + 1e-12))
    except Exception:
        return 0.0


def hedge_beta(log_a: pd.Series, log_b: pd.Series) -> float:
    """OLS hedge ratio: log(A) = α + β·log(B)."""
    return float(np.polyfit(log_b.values, log_a.values, 1)[0])


def rolling_zscore(spread: pd.Series, window: int = ROLL_Z_WIN) -> pd.Series:
    """Trailing z-score. Mean/std are computed over the PREVIOUS `window` bars
    (shifted one bar), so z at time t uses only data available before t —
    strictly causal by construction."""
    m  = spread.rolling(window).mean().shift(1)
    sd = spread.rolling(window).std().shift(1)
    return (spread - m) / (sd + 1e-9)


def positions_from_z(z: pd.Series, entry_z: float, exit_z: float) -> pd.Series:
    """State machine on the z-score: −1 short spread (z > +entry), +1 long
    spread (z < −entry), exit to flat when |z| < exit. NaN z (warm-up) → flat.
    Returned series is the DESIRED position at each bar's close; callers must
    shift(1) before applying to returns (next-bar execution)."""
    pos, cur = [], 0
    for zi in z.values:
        if not np.isfinite(zi):
            cur = 0
        elif cur == 0:
            cur = -1 if zi > entry_z else (1 if zi < -entry_z else 0)
        elif abs(zi) < exit_z:
            cur = 0
        pos.append(cur)
    return pd.Series(pos, index=z.index, dtype=float)


def _segment_stats(net: pd.Series, pos: pd.Series) -> dict:
    """Performance stats for one backtest segment (net daily spread P&L)."""
    eq = net.cumsum()
    n_tr = int((pos.diff().abs() > 0).sum())
    active = net[pos != 0] if len(net) else net
    sharpe = float((net.mean() / (net.std() + 1e-12)) * np.sqrt(252)) if net.std() else float("nan")
    hit = float((active > 0).mean()) if len(active) else float("nan")
    return {
        "total_pct": float(eq.iloc[-1]) * 100 if len(eq) else 0.0,
        "sharpe": sharpe,
        "hit": hit,
        "trades": n_tr,
        "max_dd_pct": float((eq - eq.cummax()).min()) * 100 if len(eq) else 0.0,
        "equity": eq,
        "n_days": int(len(net)),
    }


def bootstrap_sharpe_ci(net: pd.Series, n_boot: int = 1000,
                        lo: float = 5, hi: float = 95, seed: int = SEED):
    """IID bootstrap CI for the annualized Sharpe of a daily P&L series.
    (IID resampling ignores autocorrelation — stated in the UI caveat.)"""
    x = np.asarray(net, dtype=float)
    x = x[np.isfinite(x)]
    if len(x) < 20:
        return None
    rng = np.random.default_rng(seed)
    sharpes = []
    for _ in range(n_boot):
        s = rng.choice(x, size=len(x), replace=True)
        sd = s.std()
        sharpes.append((s.mean() / (sd + 1e-12)) * np.sqrt(252))
    return float(np.percentile(sharpes, lo)), float(np.percentile(sharpes, hi))


def pair_formation_metrics(pa: pd.Series, pb: pd.Series, lookback: int = 504,
                           form_frac: float = FORM_FRAC):
    """Formation-window-only metrics for candidate ranking: return correlation,
    hedge β and EG ADF t-stat — computed on the FIRST `form_frac` of the
    aligned sample, so selection never sees the trading window.
    Returns None when overlap is insufficient."""
    px = pd.concat([pa, pb], axis=1, join="inner").dropna()
    if len(px) < 120:
        return None
    px.columns = ["A", "B"]
    if len(px) > lookback:
        px = px.tail(int(lookback))
    split = int(len(px) * form_frac)
    form = px.iloc[:split]
    la, lb = np.log(form["A"]), np.log(form["B"])
    beta = hedge_beta(la, lb)
    spread_f = la - beta * lb
    return {
        "px": px,
        "split": split,
        "corr": float(form["A"].pct_change().corr(form["B"].pct_change())),
        "beta": beta,
        "adf_form": adf_tstat(spread_f.values),
    }


def split_sample_backtest(px: pd.DataFrame, beta: float, split: int,
                          entry_z: float = 2.0, exit_z: float = 0.5,
                          tc_bps: float = 10.0, roll_window: int = ROLL_Z_WIN) -> dict:
    """Backtest the mean-reversion rule with a frozen formation-window β and a
    causal rolling z-score; report formation and trading segments separately.

      spread_t = log(A_t) − β·log(B_t)          (β fitted on formation only)
      z_t      = (spread_t − mean_{t−w..t−1}) / std_{t−w..t−1}
      position = state machine on z, executed NEXT bar; P&L net of tc_bps/side.
    """
    la, lb = np.log(px["A"]), np.log(px["B"])
    spread = la - beta * lb
    z = rolling_zscore(spread, roll_window)

    pos_desired = positions_from_z(z, entry_z, exit_z)
    pos = pos_desired.shift(1).fillna(0)          # next-bar execution — no look-ahead
    pnl  = pos * spread.diff().fillna(0)          # additive log-spread P&L
    cost = pos.diff().abs().fillna(0) * (tc_bps / 1e4)
    net  = pnl - cost

    oos = slice(split, None)
    stats_oos  = _segment_stats(net.iloc[oos], pos.iloc[oos])
    stats_form = _segment_stats(net.iloc[:split], pos.iloc[:split])
    ci = bootstrap_sharpe_ci(net.iloc[oos])

    return {
        "spread": spread, "z": z, "pos": pos, "net": net,
        "equity": net.cumsum(),
        "split": split,
        "oos": stats_oos, "form": stats_form,
        "sharpe_ci90": ci,
        "z_now": float(z.iloc[-1]) if np.isfinite(z.iloc[-1]) else float("nan"),
        "adf_trade": adf_tstat(spread.iloc[oos].values),
    }


def ou_half_life(spread: pd.Series) -> float:
    """Ornstein–Uhlenbeck half-life (days) from an AR(1) fit on the spread."""
    d_s = spread.diff().dropna()
    lag = spread.shift(1).dropna().reindex(d_s.index)
    if len(d_s) <= 5:
        return float("nan")
    phi = float(np.polyfit(lag.values, d_s.values, 1)[0])
    return (-np.log(2) / phi) if phi < 0 else float("nan")


def select_hedge_leg(price_a: pd.Series, candidates: dict, lookback: int = 504):
    """Rank candidate hedge legs by FORMATION-window behaviour only:
    cointegrated candidates (ADF < 5% critical value) first, then |corr|.
    `candidates` maps ticker → price Series. Returns (ticker, metrics) or None."""
    best = None
    for tk, pb in candidates.items():
        if pb is None:
            continue
        m = pair_formation_metrics(price_a, pb, lookback)
        if m is None or not np.isfinite(m["corr"]):
            continue
        key = (m["adf_form"] < COINT_CRIT, abs(m["corr"]))
        if best is None or key > best[2]:
            best = (tk, m, key)
    return (best[0], best[1]) if best else None


# ═════════════════════════════════════════════════════════════════════════════
# ══ module: scenarios.py
# ═════════════════════════════════════════════════════════════════════════════

# =============================================================================
#  Price scenarios — empirical volatility cone (honest uncertainty, no alpha)
#
#  v1 headlined a 21-day expected-return prediction from a Ridge model. That
#  model's own artifact reports OOS R² = −0.03 and hit rate ≈ 53% — i.e. no
#  out-of-sample predictive power (its metadata even says shipped=False).
#  Showing its point forecast as bull/bear price targets was decorative.
#
#  v2 inverts the framing: the headline object is the VOLATILITY CONE — the
#  ticker's own realized volatility scaled by √t under a zero-drift lognormal
#  assumption. That is a defensible, measurable statement about uncertainty.
#  The model-evaluation result (near-zero OOS R²) is disclosed as a finding:
#  "we tested return prediction; the honest output is the band, not a point."
# =============================================================================
import os

import numpy as np
import pandas as pd


HORIZON_DAYS = 21
BAND_K       = 1.5    # cone half-width in σ units (≈ 87% two-sided coverage if ~normal)
VOL_WINDOW   = 252    # trailing window for realized daily vol

_scenario_model = "unloaded"


def get_scenario_model():
    """Load the Part-6 model artifact if present — used ONLY to report its
    out-of-sample evaluation (R², hit rate), not to produce forecasts, unless
    it ever demonstrates positive OOS R²."""
    global _scenario_model
    if _scenario_model != "unloaded":
        return _scenario_model
    here = os.path.dirname(os.path.abspath(__file__))
    for p in (SCENARIO_MODEL_FILE, os.path.join(here, SCENARIO_MODEL_FILE)):
        if os.path.exists(p):
            try:
                import joblib
                _scenario_model = joblib.load(p)
                print(f"[startup] scenario model artifact loaded "
                      f"(OOS R²={_scenario_model.get('oos_r2', float('nan')):.3f}).")
                return _scenario_model
            except Exception as e:
                print("[scenario] artifact load failed:", e)
    _scenario_model = None
    return _scenario_model


def realized_daily_vol(close: pd.Series, window: int = VOL_WINDOW) -> float:
    """Std of trailing daily log returns. NaN when history is too short."""
    lr = np.log(close.astype(float)).diff().dropna().tail(window)
    if len(lr) < 20:
        return float("nan")
    return float(lr.std())


def vol_cone(p0: float, sigma_daily: float, horizon: int = HORIZON_DAYS,
             k: float = BAND_K, drift_daily: float = 0.0) -> dict:
    """Lognormal volatility cone: price bands that widen with √t.

        upper_t = p0 · exp(μ·t + k·σ·√t)
        lower_t = p0 · exp(μ·t − k·σ·√t)

    Default drift μ = 0: over 21 days, any defensible drift estimate is an
    order of magnitude smaller than the vol term, and the shipped return
    model has negative OOS R² — so a zero-drift band is the honest choice.
    Returns arrays for t = 1..horizon plus the terminal bull/base/bear levels.
    """
    t = np.arange(1, horizon + 1, dtype=float)
    mid   = p0 * np.exp(drift_daily * t)
    upper = p0 * np.exp(drift_daily * t + k * sigma_daily * np.sqrt(t))
    lower = p0 * np.exp(drift_daily * t - k * sigma_daily * np.sqrt(t))
    return {
        "t": t, "mid": mid, "upper": upper, "lower": lower,
        "terminal": {
            "bull": float(upper[-1]),
            "base": float(mid[-1]),
            "bear": float(lower[-1]),
            "half_width_pct": float(np.exp(k * sigma_daily * np.sqrt(horizon)) - 1),
        },
    }


def model_evaluation_note() -> dict | None:
    """Evaluation metadata of the Part-6 return model, for honest disclosure.
    None when the artifact is absent."""
    b = get_scenario_model()
    if not isinstance(b, dict):
        return None
    return {
        "name":     b.get("name", "?"),
        "oos_r2":   b.get("oos_r2", float("nan")),
        "hit_rate": (b.get("comparison", {}).get("HitRate", {}) or {}).get(b.get("name"), None),
        "horizon":  int(b.get("horizon_days", HORIZON_DAYS)),
        "usable":   isinstance(b.get("oos_r2"), (int, float)) and b.get("oos_r2", -1) > 0.02,
    }


# ═════════════════════════════════════════════════════════════════════════════
# ══ module: universe.py
# ═════════════════════════════════════════════════════════════════════════════

# =============================================================================
#  Research universe — dataset load + cross-sectional factor engine
#
#  The 200-ticker universe table is DATASET-BACKED and instant (v1's "Research
#  Universe" tab fired up to 45 sequential live yfinance fetches per load and
#  still showed less than a quarter of the universe — replaced).
#
#  Provenance is disclosed in the UI: the factor inputs are the dataset's
#  SYNTHETIC fundamentals. The ranking machinery (winsorized cross-sectional
#  z-scores, optional sector-neutralization) is the real methodology.
# =============================================================================
import numpy as np
import pandas as pd


_dataset_df: pd.DataFrame | None = None
_factor_df:  pd.DataFrame | None = None


def winsorized_zscore(series: pd.Series, p: float = 0.01) -> pd.Series:
    """Cross-sectional z-score after clipping to the [p, 1−p] quantiles.
    NaNs (missing fundamentals) map to 0 = neutral exposure."""
    s = pd.to_numeric(series, errors="coerce")
    lo, hi = s.quantile(p), s.quantile(1 - p)
    s = s.clip(lo, hi)
    sd = s.std(ddof=0)
    return ((s - s.mean()) / (sd if sd and not np.isnan(sd) else 1.0)).fillna(0.0)


def build_factor_scores(ticker_df: pd.DataFrame, sector_neutral: bool = True,
                        min_sector_n: int = 5) -> pd.DataFrame:
    """Compute Value/Quality/Momentum z-score factors for a ticker-level frame.

    sector_neutral=True (default) z-scores each input WITHIN its sector, so a
    'cheap' stock means cheap versus its own sector, not versus the whole
    market — otherwise the Value factor is mostly a sector bet (short tech,
    long energy). Sectors with fewer than `min_sector_n` names fall back to
    the global z-score to avoid meaningless tiny-group standardization."""
    tk = ticker_df.copy()
    present = [c for c in FACTOR_INPUT_COLS if c in tk.columns]

    def _z(col: str) -> pd.Series:
        if not sector_neutral or "sector" not in tk.columns:
            return winsorized_zscore(tk[col])
        global_z = winsorized_zscore(tk[col])
        out = pd.Series(0.0, index=tk.index)
        for sec, idx in tk.groupby("sector").groups.items():
            if len(idx) >= min_sector_n:
                out.loc[idx] = winsorized_zscore(tk.loc[idx, col]).values
            else:
                out.loc[idx] = global_z.loc[idx].values
        return out

    zcols = {c: _z(c) for c in present}
    for fname, cols in FACTOR_DEFS.items():
        parts = [sign * zcols[col] for col, sign in cols if col in zcols]
        tk[fname] = pd.concat(parts, axis=1).mean(axis=1) if parts else 0.0
    return tk


def load(dataset_repo: str = DATASET_REPO):
    """Load the HF dataset once at startup, apply the quality filter, extend the
    sector map, and precompute per-ticker aggregates for the factor engine."""
    global _dataset_df, _factor_df
    from datasets import load_dataset  # heavy import stays out of test paths

    print("[startup] Loading HuggingFace dataset …")
    ds = load_dataset(dataset_repo, split="train")
    df = ds.to_pandas()
    if "word_count" in df.columns and "vocab_diversity" in df.columns:
        df = df[(df["word_count"] >= 10) & (df["vocab_diversity"] > 0.5)].reset_index(drop=True)
    _dataset_df = df

    if "sector" in df.columns:
        SECTOR_MAP.update(df.drop_duplicates("ticker").set_index("ticker")["sector"].to_dict())

    _factor_df = _build_ticker_table(df)
    print(f"[startup] Universe ready — {len(_factor_df)} tickers.")


def _build_ticker_table(df: pd.DataFrame) -> pd.DataFrame:
    """Per-ticker aggregate: mean synthetic fundamentals + corpus sentiment mix."""
    present = [c for c in FACTOR_INPUT_COLS if c in df.columns]
    g = df.groupby("ticker")
    tk = g[present].mean().reset_index() if present else pd.DataFrame({"ticker": sorted(df["ticker"].unique())})
    tk["sector"] = tk["ticker"].map(SECTOR_MAP).fillna("Unknown")
    tk["notes"] = tk["ticker"].map(g.size())
    if "sentiment_label" in df.columns:
        tk["bull_pct"] = tk["ticker"].map(g["sentiment_label"].apply(lambda s: (s == 2).mean() * 100))
        tk["bear_pct"] = tk["ticker"].map(g["sentiment_label"].apply(lambda s: (s == 0).mean() * 100))
    return tk


def dataset_loaded() -> bool:
    return _factor_df is not None and not _factor_df.empty


def sectors() -> list:
    if _dataset_df is not None and "sector" in _dataset_df.columns:
        return sorted(_dataset_df["sector"].dropna().unique().tolist())
    return []


def factor_screen(w_value: float, w_quality: float, w_momentum: float,
                  selected_sectors: list, sector_neutral: bool = True,
                  top_n: int = 200) -> pd.DataFrame:
    """Rank the universe by a user-weighted blend of factor z-scores.
    Returns the display-ready leaderboard (all matching tickers up to top_n)."""
    if not dataset_loaded():
        return pd.DataFrame({"Info": ["Dataset not loaded."]})

    d = build_factor_scores(_factor_df, sector_neutral=sector_neutral)
    if selected_sectors:
        d = d[d["sector"].isin(selected_sectors)]
    if d.empty:
        return pd.DataFrame({"Info": ["No tickers match the selected sectors."]})

    total = (w_value or 0) + (w_quality or 0) + (w_momentum or 0)
    if total <= 0:
        w_value = w_quality = w_momentum = 1.0
        total = 3.0
    d["Score"] = (w_value * d["Value"] + w_quality * d["Quality"]
                  + w_momentum * d["Momentum"]) / total

    # Attractiveness /100 on a calibrated scale: 50 = universe average, and every
    # +-1 sigma of blended factor tilt moves it +-20 points, clamped to [5, 95] so no
    # stock can read as "perfect" or "worthless". Bands reuse the Analyze scorecard
    # thresholds (>=65 attractive, >=40 neutral). A relative screen, not a forecast.
    pts = (50 + 20 * d["Score"]).clip(5, 95).round(0).astype(int)
    band = pts.map(lambda s: "🟢" if s >= 65 else ("🟡" if s >= 40 else "🔴"))
    d["Attract"] = band.str.cat(pts.astype(str), sep=" ") + "/100"

    d = d.sort_values("Score", ascending=False).head(int(top_n)).reset_index(drop=True)
    d.index += 1
    d.index.name = "Rank"

    def _z(col):                       # readable signed tilt, e.g. "+1.29" / "−0.74"
        return d[col].map(lambda v: f"{v:+.2f}".replace("-", "−"))

    out = pd.DataFrame({
        "Ticker": d["ticker"], "Sector": d["sector"],
        "Attractiveness": d["Attract"],
        "Value": _z("Value"), "Quality": _z("Quality"), "Momentum": _z("Momentum"),
    }, index=d.index)
    if "bull_pct" in d.columns:
        out["Corpus Bull"] = d["bull_pct"].round(0).astype(int).astype(str) + "%"
    return out


# ═════════════════════════════════════════════════════════════════════════════
# ══ module: peers.py
# ═════════════════════════════════════════════════════════════════════════════

# =============================================================================
#  Peer discovery — two engines, honestly labelled:
#
#  1) LIVE-profile peers: cosine similarity between standardized vectors of 11
#     live features (technicals + fundamentals + market signal) over the
#     bellwether universe. Plain numpy cosine — v1's UI claimed "PCA + FAISS"
#     for this engine while the code did neither; the label now matches.
#  2) Narrative peers: FAISS cosine over the prebuilt MPNet text index of the
#     dataset's research notes (real FAISS, built in notebook 03).
# =============================================================================
import os
import threading

import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler


PEER_FEATS = ["rsi_14", "macd_norm", "bb_pct_b", "pct_change_1m", "pct_change_3m",
              "net_margin", "roe", "revenue_growth_yoy", "pe_ratio",
              "market_signal_score", "volume_ratio"]

_peer_scaler = _peer_mat = _peer_tickers = _peer_secs = _peer_med = None
_peer_state = "cold"          # cold → building → ready | failed
_peer_lock = threading.Lock()

_faiss_index  = None
_text_tickers: list = []
_embed_model  = None


def peer_vector(data: dict) -> np.ndarray:
    """Extract the 11 live features (MACD normalized by price so it is
    comparable across price levels). Missing values → NaN (imputed later)."""
    price = data.get("price") or 1.0
    md = data.get("macd_diff")
    md = (md / price * 100.0) if isinstance(md, (int, float)) \
        and not (isinstance(md, float) and np.isnan(md)) and price else np.nan
    raw = {"rsi_14": data.get("rsi_14"), "macd_norm": md, "bb_pct_b": data.get("bb_pct_b"),
           "pct_change_1m": data.get("pct_change_1m"), "pct_change_3m": data.get("pct_change_3m"),
           "net_margin": data.get("net_margin"), "roe": data.get("roe"),
           "revenue_growth_yoy": data.get("revenue_growth_yoy"), "pe_ratio": data.get("pe_ratio"),
           "market_signal_score": data.get("market_signal_score"),
           "volume_ratio": data.get("volume_ratio")}
    out = []
    for f in PEER_FEATS:
        v = raw.get(f)
        out.append(float(v) if isinstance(v, (int, float))
                   and not (isinstance(v, float) and np.isnan(v)) else np.nan)
    return np.array(out, dtype=float)


def build_live_index():
    """Build the live-feature peer index (one fetch per bellwether, cached by
    market_data). Runs in a background thread at startup so the first Analyze
    click doesn't absorb ~40 sequential fetches; safe to call repeatedly."""
    global _peer_scaler, _peer_mat, _peer_tickers, _peer_secs, _peer_med, _peer_state
    with _peer_lock:
        if _peer_state in ("building", "ready"):
            return
        _peer_state = "building"
    rows, tks, secs = [], [], []
    for tk in DEMO_TICKERS:
        d = fetch_live_data(tk, period="6mo")
        if d.get("error"):
            continue
        rows.append(peer_vector(d)); tks.append(tk); secs.append(SECTOR_MAP.get(tk, "Unknown"))
    if len(rows) < 5:
        print("[peers] too few live tickers resolved — peer index disabled.")
        _peer_state = "failed"
        return
    M = np.vstack(rows)
    med = np.nanmedian(M, axis=0)
    med = np.where(np.isnan(med), 0.0, med)
    nan = np.where(np.isnan(M))
    M[nan] = np.take(med, nan[1])                       # impute column medians
    sc = StandardScaler().fit(M)
    Z = sc.transform(M)
    Z = Z / (np.linalg.norm(Z, axis=1, keepdims=True) + 1e-10)  # unit rows → cosine
    _peer_scaler, _peer_mat, _peer_tickers, _peer_secs, _peer_med = \
        sc, Z.astype("float32"), tks, secs, med
    _peer_state = "ready"
    print(f"[peers] live peer index ready — {len(tks)} tickers × {len(PEER_FEATS)} features")


def find_live_peers(data: dict, top_k: int = 5) -> pd.DataFrame:
    """Most similar stocks by live financial+technical profile (cosine in the
    same standardized 11-feature space as the query). Works for ANY ticker."""
    if _peer_state == "cold":
        build_live_index()   # synchronous fallback if the background build never ran
    if _peer_mat is None:
        return pd.DataFrame({"Info": ["Peer index unavailable (live market data blocked)."]})
    qticker = (data.get("ticker") or "").upper()
    q = peer_vector(data)
    q = np.where(np.isnan(q), _peer_med, q)
    qz = _peer_scaler.transform(q.reshape(1, -1))[0]
    qz = qz / (np.linalg.norm(qz) + 1e-10)
    sims = _peer_mat @ qz
    rows = []
    for i in np.argsort(-sims):
        if _peer_tickers[i] == qticker:
            continue
        rows.append({"Ticker": _peer_tickers[i], "Sector": _peer_secs[i],
                     "Cosine Similarity": f"{float(sims[i]):.4f}"})
        if len(rows) >= top_k:
            break
    df = pd.DataFrame(rows).reset_index(drop=True)
    df.index += 1
    df.index.name = "Rank"
    return df


# ── Narrative (text) peers ────────────────────────────────────────────────────

def init_text_index():
    """Load the prebuilt FAISS text-ticker index + the matching encoder.

    The encoder MUST be the model that built the index. Notebook 03 records its
    measured bake-off winner in winner.json next to the index — that is the
    authoritative source. The dim heuristic remains only as a legacy fallback;
    it cannot distinguish two 384-dim encoders (MiniLM vs BGE-small)."""
    global _faiss_index, _text_tickers, _embed_model
    import json

    import faiss
    from sentence_transformers import SentenceTransformer

    here = os.path.dirname(os.path.abspath(__file__))
    ti = os.path.join(here, TEXT_INDEX_FILE)
    tm = os.path.join(here, TEXT_MAPPING_FILE)
    if os.path.exists(ti) and os.path.exists(tm):
        print("[startup] Loading text ticker FAISS index …")
        _faiss_index = faiss.read_index(ti)
        _map = pd.read_pickle(tm)
        _text_tickers = list(_map["ticker"]) if hasattr(_map, "columns") else list(_map)
        dim = _faiss_index.d
        chosen = None
        for wj in (os.path.join(here, "winner.json"),
                   os.path.join(here, "..", "..", "v2", "v2_out", "winner.json")):
            if not os.path.exists(wj):
                continue
            try:
                meta = json.load(open(wj))
                if int(meta.get("dim", -1)) == dim:
                    chosen = meta["hf_id"]
                    print(f"[startup] encoder from winner.json: {chosen}")
                    break
                print(f"[startup] winner.json dim {meta.get('dim')} ≠ index dim {dim} — ignoring")
            except Exception as e:
                print("[startup] unreadable winner.json:", e)
        if chosen is None:
            chosen = "sentence-transformers/all-MiniLM-L6-v2" if dim == 384 else TEXT_MODEL
            print(f"[startup] no matching winner.json — dim heuristic → {chosen}")
        print(f"[startup] text index dim={dim} → encoder {chosen}")
        _embed_model = SentenceTransformer(chosen)
    else:
        print("[startup] text FAISS index not found — narrative peers disabled.")


def _live_descriptor(ticker: str, data: dict) -> str:
    """Short text descriptor from live data so off-universe tickers can be
    embedded into the note-text space."""
    sec = SECTOR_MAP.get(ticker, data.get("sector", "the market"))

    def g(k, fmt="{:.1f}"):
        v = data.get(k)
        try:
            return fmt.format(float(v))
        except Exception:
            return "n/a"
    return (f"{ticker} is a {sec} company. Forward P/E {g('pe_ratio')}, "
            f"revenue growth {g('revenue_growth_yoy')}%, beta {g('beta', '{:.2f}')}. "
            f"Equity research note on {ticker} covering valuation, growth, margins and risk.")


def text_peers(ticker: str, top_k: int = 5, data: dict | None = None) -> list:
    """Narrative peers: [(ticker, sector, cosine), …] via the FAISS text index.
    Universe tickers reuse their indexed vector; off-universe tickers are
    embedded from a live-data descriptor. [] when the index is unavailable."""
    if _faiss_index is None or not _text_tickers:
        return []
    import faiss
    try:
        if ticker in _text_tickers:
            i = _text_tickers.index(ticker)
            q = _faiss_index.reconstruct(int(i)).reshape(1, -1).astype("float32").copy()
        elif data is not None and _embed_model is not None:
            q = _embed_model.encode([_live_descriptor(ticker, data)],
                                    convert_to_numpy=True).astype("float32")
        else:
            return []
        faiss.normalize_L2(q)
        scores, idxs = _faiss_index.search(q, min(top_k + 1, len(_text_tickers)))
        rows = []
        for sc, j in zip(scores[0], idxs[0]):
            tk = _text_tickers[int(j)]
            if tk == ticker:
                continue
            rows.append((tk, SECTOR_MAP.get(tk, "Unknown"), float(sc)))
            if len(rows) >= top_k:
                break
        return rows
    except Exception:
        return []


# ═════════════════════════════════════════════════════════════════════════════
# ══ module: llm.py
# ═════════════════════════════════════════════════════════════════════════════

# =============================================================================
#  Text generation — Mistral-7B-Instruct-v0.2 is the ONLY generation model:
#    1) Mistral-7B-Instruct via the HF Inference API (needs HF_TOKEN)
#    2) deterministic template (no LLM — always succeeds)
#  Every completion reports which tier produced it so the UI can disclose
#  provenance — a template note must never be presented as LLM output.
# =============================================================================
import re

import numpy as np


TIER_API      = f"{GEN_MODEL.split('/')[-1]} · HF Inference API"
TIER_TEMPLATE = "deterministic template · no LLM available"

_inf_client = None


def init_client():
    """Create the HF Inference client once at startup (no-op without a token)."""
    global _inf_client
    if not HF_TOKEN:
        print("[startup] HF_TOKEN not set — generation will use the deterministic template.")
        return
    from huggingface_hub import InferenceClient
    try:
        # Pinned provider: featherless-ai is the only Inference Provider serving
        # Mistral-7B-Instruct-v0.2 (chat/conversational task). "auto" routing has
        # been observed to miss it ("model_not_supported"), so we route explicitly.
        _inf_client = InferenceClient(token=HF_TOKEN, provider="featherless-ai")
    except TypeError:
        _inf_client = InferenceClient(token=HF_TOKEN)   # older hub: no provider kwarg
    print("[startup] HF Inference client initialised (provider: featherless-ai).")


NOTE_WORD_CAP = 220   # the prompt asks for 100–150 words; keep short notes whole


def _postprocess_note(text: str, single_paragraph: bool = True) -> str:
    """Trim generation artefacts. In note mode (single_paragraph=True) also cut
    where the model starts echoing the few-shot scaffold and flatten markdown
    for the plain-text note box — small models often answer in headed markdown,
    so trimming to a literal first paragraph would keep only a heading (or
    nothing at all). Structured outputs (the research brief's tagged sections)
    pass single_paragraph=False and are returned whole."""
    note = (text or "").strip()
    if "[INST]" in note:
        note = note.split("[INST]")[0].strip()
    if not single_paragraph:
        return note
    # Cut trailing few-shot echoes ("### Example 3 …", "### Now write …")
    note = re.split(r"\n#{1,6}\s*(?:Example|Now write)", note)[0].strip()
    # Flatten markdown decoration: heading markers and bold/italics
    note = re.sub(r"^#{1,6}\s*", "", note, flags=re.M)
    note = re.sub(r"\*{1,3}", "", note).strip()
    # Small models often parrot the prompt's fact block back before writing.
    # Drop pure echo lines (field labels / metric recaps); keep real prose.
    _ECHO = re.compile(r"^\s*(Company|Sector|Scorecard|RSI[- ]?14|MACD diff|BB ?%B|3M Return|"
                       r"Beta|ATR[- ]?14|52W Range|Fundamentals|Key Metrics? ?(Recap)?|Note|"
                       r"[A-Z]{1,6} \([^)]+\))\s*:?\s*[-—|:]?", re.I)
    kept = [ln for ln in note.splitlines()
            if not (_ECHO.match(ln) and (len(ln.split()) <= 14 or ln.count("|") >= 2))]
    cleaned = "\n".join(kept).strip()
    if len(cleaned.split()) >= 30:      # never strip a note down to nothing
        note = cleaned
    if len(note.split()) <= NOTE_WORD_CAP:
        return note
    # Over budget → first substantive paragraph (≥30 words), else the longest
    paras = [p.strip() for p in note.split("\n\n") if p.strip()]
    for p in paras:
        if len(p.split()) >= 30:
            return p
    return max(paras, key=lambda p: len(p.split()), default=note)


def llm_complete(prompt: str, max_tokens: int = 240, temperature: float = 0.5,
                 single_paragraph: bool = True) -> tuple[str, str]:
    """Completion via Mistral-7B-Instruct on the HF Inference API → (text, tier).
    ('', '') when the API is unavailable — callers fall back to their
    deterministic template tier (never another LLM)."""
    if _inf_client is not None:
        try:
            r = _inf_client.chat_completion(
                messages=[{"role": "user", "content": prompt}],
                model=GEN_MODEL, max_tokens=max_tokens,
                temperature=temperature, top_p=0.9)
            t = _postprocess_note(r.choices[0].message.content, single_paragraph)
            if t:
                return t, TIER_API
        except Exception as e:
            # No text_generation retry: featherless-ai serves this model as
            # chat/conversational only, so that path can never succeed.
            print(f"[generation] chat_completion failed ({e}); falling back to template.")
    return "", ""


# ── Analyst note ──────────────────────────────────────────────────────────────

FEW_SHOT_EXAMPLES = """\
### Example 1
Company: NVDA (Technology, PROFITABLE)
Key metrics: RSI=58, MACD diff=+0.32, Net Margin=55%, ROE=1.23, Rev Growth=122%, P/E=42x, Score=81/100
Note: NVIDIA continues to dominate the AI accelerator market with explosive revenue growth of 122% YoY \
driven by unprecedented demand for its H100/A100 GPU clusters. Net margin expansion to 55% underscores \
the firm's extraordinary pricing power. Technically the stock trades in neutral RSI territory with \
positive MACD momentum — not yet overbought despite year-to-date gains. Primary risk: customer \
concentration in hyperscalers and potential competition from custom silicon. Scorecard: ATTRACTIVE.

### Example 2
Company: IONQ (Quantum, PRE-PROFIT)
Key metrics: RSI=41, MACD diff=-0.12, Rev Growth=77%, P/S=18x, Score=52/100
Note: IonQ is advancing its trapped-ion platform with 77% YoY revenue growth, though the company \
remains pre-profit as it scales its quantum-computing-as-a-service model. The elevated P/S of 18x \
reflects speculative premium typical of quantum plays at this commercialisation stage. Technical \
signals are slightly bearish (MACD below signal). Investors should size positions accordingly given \
binary outcomes contingent on coherence-time roadmap execution. Scorecard: NEUTRAL.
"""


def _fmt_or_na(v, spec, positive_only=False):
    try:
        v = float(v)
        if np.isnan(v) or (positive_only and v <= 0):
            return "N/A"
        return spec.format(v)
    except (TypeError, ValueError):
        return "N/A"


def build_note_prompt(data: dict, score_data: dict) -> str:
    """Few-shot prompt grounding the note in the computed metrics."""
    ticker = data.get("ticker", "UNK")
    sector = data.get("sector", "Unknown")
    pre_p  = data.get("is_pre_profit", False)
    rsi    = data.get("rsi_14", 50.0) or 50.0
    macd_d = data.get("macd_diff", 0.0) or 0.0
    bb     = data.get("bb_pct_b", 0.5) or 0.5
    r3m    = data.get("pct_change_3m", 0.0) or 0.0
    beta   = data.get("beta", 1.0) or 1.0
    atr    = data.get("atr_14", 1.0) or 1.0
    price  = data.get("price", 0.0) or 0.0
    high52 = data.get("price_52w_high", price) or price
    low52  = data.get("price_52w_low", price) or price
    score  = score_data.get("composite", 50)
    signal = score_data.get("signal", "NEUTRAL")
    cname  = data.get("company_name", ticker)

    rsi_label  = "oversold" if rsi < 30 else "overbought" if rsi > 70 else "neutral"
    macd_label = "bullish crossover" if macd_d > 0 else "bearish crossover"
    bb_label   = ("near lower band (oversold)" if bb < 0.2
                  else "near upper band (overbought)" if bb > 0.8 else "mid-band")

    if pre_p:
        fund_summary = (
            f"Pre-profit growth-stage company; revenue growth "
            f"{_fmt_or_na(data.get('revenue_growth_yoy'), '{:.1%}')} YoY, "
            f"P/S ratio {_fmt_or_na(data.get('ps_ratio'), '{:.1f}x')}. "
            f"Profitability metrics not applicable.")
    else:
        fund_summary = (
            f"ROE {_fmt_or_na(data.get('roe'), '{:.1%}')}, "
            f"net margin {_fmt_or_na(data.get('net_margin'), '{:.1%}')}, "
            f"revenue growth {_fmt_or_na(data.get('revenue_growth_yoy'), '{:.1%}')} YoY, "
            f"trailing P/E {_fmt_or_na(data.get('pe_ratio'), '{:.1f}x', positive_only=True)}.")

    return (
        f"You are a senior equity research analyst at a top-tier investment bank. "
        f"Write a concise, professional analyst note (100–150 words) for the stock below.\n\n"
        f"{FEW_SHOT_EXAMPLES}\n\n"
        f"### Now write the note for:\n"
        f"Company: {ticker} ({cname}) | Sector: {sector} | "
        f"{'PRE-PROFIT' if pre_p else 'PROFITABLE'}\n"
        f"Scorecard: {score}/100 ({signal})\n"
        f"RSI-14: {rsi:.1f} ({rsi_label}) | MACD diff: {macd_d:+.4f} ({macd_label}) | "
        f"BB %B: {bb:.2f} ({bb_label})\n"
        f"3M Return: {r3m:+.1f}% | Beta: {beta:.2f} | ATR-14: ${atr:.2f}\n"
        f"52W Range: ${low52:.2f}–${high52:.2f}\n"
        f"Fundamentals: {fund_summary}\n\n"
        f"Note:"
    )


def template_note(data: dict, score_data: dict) -> str:
    """Deterministic template note — the always-available tier 3."""
    ticker = data.get("ticker", "UNK")
    sector = data.get("sector", "Unknown")
    pre_p  = data.get("is_pre_profit", False)
    price  = data.get("price", 0.0) or 0.0
    rsi    = data.get("rsi_14", 50.0) or 50.0
    macd_d = data.get("macd_diff", 0.0) or 0.0
    bb     = data.get("bb_pct_b", 0.5) or 0.5
    r3m    = data.get("pct_change_3m", 0.0) or 0.0
    beta   = data.get("beta", 1.0) or 1.0
    atr    = data.get("atr_14", 1.0) or 1.0
    high52 = data.get("price_52w_high", price) or price
    low52  = data.get("price_52w_low", price) or price
    score  = score_data.get("composite", 50)
    signal = score_data.get("signal", "NEUTRAL")
    cname  = data.get("company_name", ticker)

    rsi_desc = ("oversold territory suggesting potential mean-reversion upside" if rsi < 30
                else "overbought territory warranting caution" if rsi > 70
                else "neutral territory")
    macd_desc = ("positive MACD divergence signals near-term bullish momentum" if macd_d > 0
                 else "negative MACD divergence signals near-term bearish pressure")
    bb_desc = ("price near lower Bollinger Band indicating oversold conditions" if bb < 0.2
               else "price near upper Bollinger Band indicating overbought conditions" if bb > 0.8
               else "price trading mid-band")

    if pre_p:
        rg_s = _fmt_or_na(data.get("revenue_growth_yoy"), "{:.1%}")
        fund_line = (f"{cname} is a pre-profit {sector} company posting revenue growth of "
                     f"{rg_s if rg_s != 'N/A' else 'an undisclosed rate'} YoY. "
                     f"Profitability metrics remain inapplicable at this stage.")
    else:
        fund_line = (f"{cname} demonstrates ROE of {_fmt_or_na(data.get('roe'), '{:.1%}')} and "
                     f"net margin of {_fmt_or_na(data.get('net_margin'), '{:.1%}')}, trading at a "
                     f"trailing P/E of {_fmt_or_na(data.get('pe_ratio'), '{:.1f}x', positive_only=True)}.")

    beta_valid = isinstance(beta, (int, float)) and not np.isnan(beta)
    beta_s = f"{beta:.2f}" if beta_valid else "N/A"
    risk = ("moderate" if not beta_valid else
            "elevated" if abs(beta) > 1.5 else
            "moderate" if abs(beta) > 0.8 else "subdued")

    return (
        f"{cname} ({ticker}) — {sector} | Scorecard {score}/100 | {signal}\n\n"
        f"Trading at ${price:.2f} (52W range: ${low52:.2f}–${high52:.2f}), the stock "
        f"is currently in {rsi_desc} (RSI {rsi:.1f}). {macd_desc.capitalize()}, with {bb_desc}. "
        f"Three-month return stands at {r3m:+.1f}%. {fund_line} "
        f"With a beta of {beta_s} and ATR-14 of ${atr:.2f}, the risk profile is {risk}. "
        f"Our heuristic scorecard assigns {score}/100 — {signal}."
    )


def generate_analyst_note(data: dict, score_data: dict) -> tuple[str, str]:
    """Mistral-7B (only LLM) → deterministic template. Returns (note, tier)
    so the UI can label which tier actually wrote the text."""
    prompt = build_note_prompt(data, score_data)
    note, tier = llm_complete(prompt, max_tokens=220, temperature=0.6)  # 100-150-word target
    if note:
        return note, tier
    return template_note(data, score_data), TIER_TEMPLATE


# ═════════════════════════════════════════════════════════════════════════════
# ══ module: documents.py
# ═════════════════════════════════════════════════════════════════════════════

# =============================================================================
#  Document research — FinBERT + our in-domain classifier, side by side
#
#  Two models score any pasted/uploaded text:
#    · FinBERT (ProsusAI/finbert) — pretrained financial sentiment, the
#      external reference model.
#    · Our in-domain classifier — trained on THIS PROJECT'S synthetic
#      research-note corpus (disclosed in the UI: agreement with FinBERT is a
#      consistency check between models, not independent validation on real
#      market text).
#
#  Long inputs are handled with overlapping token-window chunking; documents
#  above MAX_SENTENCES are truncated with an explicit notice (a full 2-hour
#  earnings call would otherwise block the request path on CPU for minutes).
# =============================================================================
import os
import re

import numpy as np


MAX_SENTENCES = 300

LABEL_MAP   = {"positive": "Bullish", "negative": "Bearish", "neutral": "Neutral"}
LABEL_COLOR = {"Bullish": "#22c55e", "Bearish": "#ef4444", "Neutral": "#f59e0b"}

_finbert  = None
_indomain = "unloaded"


def get_finbert():
    """Lazy-load the FinBERT sentiment pipeline (cached after first use)."""
    global _finbert
    if _finbert is None:
        from transformers import pipeline
        print(f"[documents] loading FinBERT {FINBERT_MODEL} …")
        _finbert = pipeline("sentiment-analysis", model=FINBERT_MODEL,
                            top_k=None, truncation=True, max_length=512)
    return _finbert


def token_chunks(tokenizer, text, max_tokens=450, overlap=50):
    """Split text into overlapping windows of ≤max_tokens model tokens.
    Returns [(chunk_text, token_count), …]; short text → a single chunk."""
    try:
        ids = tokenizer.encode(text, add_special_tokens=False)
    except Exception:
        return [(text, max(1, len(text) // 4))]
    if len(ids) <= max_tokens:
        return [(text, max(1, len(ids)))]
    step, chunks = max(1, max_tokens - overlap), []
    for start in range(0, len(ids), step):
        piece = ids[start:start + max_tokens]
        if not piece:
            break
        chunks.append((tokenizer.decode(piece), len(piece)))
        if start + max_tokens >= len(ids):
            break
    return chunks


def finbert_chunked(clf, text, max_tokens=450, overlap=50) -> dict:
    """FinBERT scores over overlapping windows, aggregated by token-length-
    weighted average. Single-chunk text degrades to one ordinary call."""
    chunks = token_chunks(clf.tokenizer, text, max_tokens, overlap)
    if len(chunks) == 1:
        out = clf(text)
        scores = out[0] if (out and isinstance(out[0], list)) else out
        return {x["label"].lower(): x["score"] for x in scores}
    raws = clf([c for c, _ in chunks])
    agg, wsum = {}, 0.0
    for (_, w), scores in zip(chunks, raws):
        for x in scores:
            k = x["label"].lower()
            agg[k] = agg.get(k, 0.0) + x["score"] * w
        wsum += w
    return {k: v / (wsum + 1e-9) for k, v in agg.items()}


def get_indomain():
    """(predict_fn, name, provenance) for our in-domain model, or (None, '', '').
    predict_fn(text) → np.array of 3 probs [bearish, neutral, bullish].
    Priority: fine-tuned DistilBERT folder → TF-IDF sklearn pipeline → none."""
    global _indomain
    if _indomain != "unloaded":
        return _indomain
    here = os.path.dirname(os.path.abspath(__file__))
    prov = "trained on this project's synthetic research-note corpus"

    for dd in ("equity-sentiment-distilbert", os.path.join(here, "equity-sentiment-distilbert")):
        if os.path.isdir(dd):
            try:
                from transformers import pipeline
                pipe = pipeline("text-classification", model=dd, top_k=None,
                                truncation=True, max_length=256)
                m = {"bearish": 0, "neutral": 1, "bullish": 2}

                def predict(t, _p=pipe, _m=m):
                    chunks = token_chunks(_p.tokenizer, t, max_tokens=240, overlap=30)
                    outs = _p([c for c, _ in chunks])
                    agg, wsum = np.zeros(3), 0.0
                    for (_c, w), out in zip(chunks, outs):
                        out = out if isinstance(out, list) else [out]
                        v = np.zeros(3)
                        for o in out:
                            k = o["label"].lower()
                            if k in _m:
                                v[_m[k]] = o["score"]
                        agg += (v / (v.sum() + 1e-9)) * w
                        wsum += w
                    return agg / (wsum + 1e-9)

                print("[documents] in-domain model: fine-tuned DistilBERT")
                _indomain = (predict, "fine-tuned DistilBERT (ours)", prov)
                return _indomain
            except Exception as e:
                print("[documents] DistilBERT load failed:", e)

    for pf in (SENTIMENT_CLF_FILE, os.path.join(here, SENTIMENT_CLF_FILE)):
        if os.path.exists(pf):
            try:
                import joblib
                mdl = joblib.load(pf)
                mdl.predict_proba(["test string"])   # must accept raw text
                # sklearn may order classes alphabetically → map columns explicitly
                classes = list(mdl.classes_)
                if all(isinstance(c, (int, np.integer)) for c in classes):
                    pos = {int(c): i for i, c in enumerate(classes)}
                    order = [pos.get(0), pos.get(1), pos.get(2)]     # 0=bear,1=neu,2=bull
                else:
                    cl = [str(c).lower() for c in classes]
                    order = [cl.index(c) if c in cl else None
                             for c in ("bearish", "neutral", "bullish")]

                def predict(t, _m=mdl, _o=order):
                    p = np.asarray(_m.predict_proba([t[:5000]])[0], dtype=float)
                    return np.array([p[i] if i is not None else 0.0 for i in _o])

                print("[documents] in-domain model: TF-IDF pipeline | classes", classes)
                _indomain = (predict, "TF-IDF sentiment model (ours)", prov)
                return _indomain
            except Exception as e:
                print("[documents] sklearn load failed:", e)
    _indomain = (None, "", "")
    return _indomain


def read_document_file(path) -> str:
    """Extract text from an uploaded .txt / .md / .pdf file. '' on failure."""
    try:
        if str(path).lower().endswith(".pdf"):
            try:
                from pypdf import PdfReader
            except Exception:
                from PyPDF2 import PdfReader
            reader = PdfReader(path)
            return "\n".join((pg.extract_text() or "") for pg in reader.pages)
        with open(path, "r", errors="ignore") as f:
            return f.read()
    except Exception:
        return ""


def detect_tickers(text) -> list:
    """Tickers mentioned in the text ($TSLA syntax or known-universe symbols)."""
    found = set(m.upper() for m in re.findall(r"\$([A-Za-z]{1,5})", text))
    for w in set(re.findall(r"\b[A-Z]{2,5}\b", text)):
        if w in SECTOR_MAP:
            found.add(w)
    return sorted(found)


SIGNAL_KW = {
    "📈 Earnings beat":    ["beat", "exceeded", "topped", "above consensus", "record revenue", "record results"],
    "📉 Earnings miss":    ["missed", "shortfall", "below consensus", "disappoint"],
    "⬆️ Upgrade":          ["upgrade", "raised to buy", "target raised", "price target raised", "outperform", "overweight"],
    "⬇️ Downgrade":        ["downgrade", "cut to", "target cut", "price target cut", "underperform", "lowered to", "underweight"],
    "🚀 Guidance raised":  ["raised guidance", "raised full-year", "guidance above", "hiked guidance", "boosted outlook"],
    "⚠️ Guidance cut":     ["cut guidance", "lowered guidance", "withdrew", "guidance below", "slashed", "trimmed outlook"],
    "💰 Buyback":          ["buyback", "repurchase"],
    "💵 Dividend":         ["dividend"],
    "🤝 M&A":              ["acquisition", "acquire", "merger", "takeover"],
    "🛑 Regulatory / legal": ["probe", "investigation", "regulatory", "lawsuit", "recall", "halt", "fine"],
}


def detect_signals(text) -> list:
    low = text.lower()
    return [name for name, kws in SIGNAL_KW.items() if any(k in low for k in kws)]


def extract_figures(text):
    """Hard numbers an analyst cares about: $ amounts and %s (deduped)."""
    money = re.findall(r"\$\s?\d[\d,]*\.?\d*\s?(?:trillion|billion|million|bn|mn|[BMTK])?\b", text)
    pcts  = re.findall(r"\d+(?:\.\d+)?\s?%", text)

    def _dedupe(xs):
        seen, out = set(), []
        for x in xs:
            x = re.sub(r"\s+", "", x.strip())
            if x and x not in seen:
                seen.add(x)
                out.append(x)
        return out
    return _dedupe(money)[:10], _dedupe(pcts)[:10]


def extract_summary(sents) -> list:
    """Extractive 2-3 sentence summary: rank by financial-keyword density +
    number density, keep the lead sentence, restore original order."""
    KW = ["revenue", "margin", "guidance", "earnings", "eps", "growth", "target", "profit",
          "loss", "demand", "cash flow", "beat", "miss", "raised", "cut", "record", "quarter",
          "valuation", "buyback", "dividend"]
    scored = []
    for i, s in enumerate(sents):
        low = s.lower()
        score = sum(low.count(k) for k in KW) + len(re.findall(r"\d", s)) * 0.2 + (2 if i == 0 else 0)
        scored.append((score, i, s))
    top = sorted(scored, key=lambda x: -x[0])[:3]
    return [s for _, _, s in sorted(top, key=lambda x: x[1])]


def split_sentences(text: str) -> tuple[list, bool]:
    """Sentence split with the MAX_SENTENCES perf guard.
    Returns (sentences, truncated_flag)."""
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if len(s.strip()) > 3]
    if not sents:
        sents = [text[:500]]
    if len(sents) > MAX_SENTENCES:
        return sents[:MAX_SENTENCES], True
    return sents, False


def score_sentences(clf, sents) -> list:
    """FinBERT per-sentence rows: [{'s', 'label', 'conf', 'signed'}, …]."""
    raw = clf(sents)
    rows = []
    for sent, scores in zip(sents, raw):
        if len(sent) > 1800:   # longer than FinBERT's window → chunked re-score
            d = finbert_chunked(clf, sent)
        else:
            d = {x["label"].lower(): x["score"] for x in scores}
        lab = max(d, key=d.get)
        rows.append({"s": sent, "label": LABEL_MAP.get(lab, "Neutral"),
                     "conf": d.get(lab, 0.0),
                     "signed": d.get("positive", 0.0) - d.get("negative", 0.0)})
    return rows


def research_brief(text, overall, net, tickers, takeaways, rows=None) -> str:
    """AI-written research brief grounded in the document; deterministic
    extractive fallback when no LLM is available. Long documents are
    pre-compressed to the most sentiment-bearing sentences (~3000 tokens)."""

    tick_s = ", ".join(tickers[:6]) if tickers else "the subject company"

    CTX_CHAR_CAP = 12000   # ≈ 3000 tokens at ~4 chars/token
    if rows:
        ranked = sorted(rows, key=lambda r: -abs(r.get("signed", 0.0)))
        picked, total = [], 0
        for r in ranked:
            s = r["s"]
            if total + len(s) > CTX_CHAR_CAP:
                continue
            picked.append(r)
            total += len(s)
        order = {id(r): i for i, r in enumerate(rows)}
        picked.sort(key=lambda r: order[id(r)])
        context = "\n".join(f"- ({r['label']}) {r['s']}" for r in picked) or text[:1600]
    else:
        context = text[:1600]

    prompt = (
        "You are a senior equity research analyst. Based ONLY on the material excerpts below "
        f"(the most sentiment-bearing statements from the document; overall tone is {overall}, "
        f"net polarity {net:+.2f}; subject: {tick_s}), write a structured research brief. "
        "Return your answer using EXACTLY these XML tags, each on its own section:\n"
        "<earnings_highlights>key beats/misses and headline numbers</earnings_highlights>\n"
        "<guidance_changes>raised/cut/maintained outlook and any new targets</guidance_changes>\n"
        "<margin_commentary>gross/operating margin direction and drivers</margin_commentary>\n"
        "<risk_flags>the most material risks (regulatory, demand, FX, competition)</risk_flags>\n"
        "<qa_signals>notable analyst Q&A tone or management evasiveness</qa_signals>\n"
        "<call>a clear BUY / HOLD / SELL with one-line rationale</call>\n"
        "Be concise; if a section is not supported by the excerpts, write 'Not discussed'.\n\n"
        f"MATERIAL EXCERPTS:\n\"\"\"{context}\"\"\"\n\nBrief:")
    # single_paragraph=False: the brief spans six tagged sections — the
    # note-style first-paragraph trim would silently drop five of them.
    out, tier = llm_complete(prompt, max_tokens=512, single_paragraph=False)
    if out:
        return _brief_tags_to_markdown(out) + f"\n\n_🤖 Generated by {tier}._"
    md = (f"**Overall signal:** {overall}  ·  net polarity {net:+.2f}\n\n"
          f"**Most material statements:**\n"
          + "\n".join(f"- _{r['s']}_  ({r['label']}, {r['conf']*100:.0f}%)" for r in takeaways))
    if tickers:
        md += f"\n\n**Tickers referenced:** {', '.join(tickers[:8])}"
    md += "\n\n_(Set an HF_TOKEN secret to enable the AI-written brief; this is the extractive fallback.)_"
    return md


BRIEF_SECTIONS = {
    "earnings_highlights": "📊 Earnings highlights",
    "guidance_changes":    "🧭 Guidance changes",
    "margin_commentary":   "📐 Margin commentary",
    "risk_flags":          "⚠️ Risk flags",
    "qa_signals":          "🎙️ Q&A signals",
    "call":                "🎯 Call",
}


def _brief_tags_to_markdown(out: str) -> str:
    """Convert the brief's <tag>…</tag> sections to markdown headings.
    gr.Markdown strips unknown HTML tags, which would erase the section
    structure. Untagged output (a model that ignored the format) passes
    through unchanged."""
    parts = []
    for tag, title in BRIEF_SECTIONS.items():
        m = re.search(rf"<{tag}>\s*(.*?)\s*(?:</{tag}>|$)", out, re.S | re.I)
        if m and m.group(1).strip():
            parts.append(f"**{title}**  \n{m.group(1).strip()}")
    if not parts:
        return out
    return "\n\n".join(parts)


# ═════════════════════════════════════════════════════════════════════════════
# ══ module: plots.py
# ═════════════════════════════════════════════════════════════════════════════

# =============================================================================
#  Matplotlib figure builders (Agg backend — headless-server safe)
# =============================================================================
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

DARK_BG, PANEL_BG = "#0f0f1a", "#131320"


def _style_axes(fig, axes):
    fig.patch.set_facecolor(DARK_BG)
    for ax in np.atleast_1d(axes):
        ax.set_facecolor(PANEL_BG)
        ax.tick_params(colors="#aaa")
        ax.spines[:].set_color("#333")


def plot_price_chart(data: dict) -> plt.Figure:
    """Price + Bollinger Bands with a volume panel."""
    hist = data.get("history", None)
    if hist is None or hist.empty:
        fig, ax = plt.subplots(figsize=(8, 3))
        ax.text(0.5, 0.5, "No price data", ha="center", va="center", transform=ax.transAxes)
        return fig

    fig, (ax1, ax2) = plt.subplots(
        2, 1, figsize=(10, 5), gridspec_kw={"height_ratios": [3, 1]}, sharex=True)
    _style_axes(fig, [ax1, ax2])

    close  = hist["Close"]
    dates  = close.index
    sma20  = close.rolling(20).mean()
    std20  = close.rolling(20).std()
    bb_up  = sma20 + 2 * std20
    bb_lo  = sma20 - 2 * std20
    volume = hist["Volume"]

    ax1.plot(dates, close, color="#4af", lw=1.5, label="Price")
    ax1.plot(dates, sma20, color="#fa0", lw=1.0, label="SMA-20", linestyle="--")
    ax1.plot(dates, bb_up, color="#888", lw=0.8, alpha=0.7)
    ax1.plot(dates, bb_lo, color="#888", lw=0.8, alpha=0.7)
    ax1.fill_between(dates, bb_lo, bb_up, alpha=0.07, color="#fff")
    ax1.set_ylabel("Price", color="#aaa")
    ax1.legend(fontsize=8, facecolor="#1a1a2e", labelcolor="#ccc", loc="upper left")
    ax1.set_title(f"{data.get('ticker','')} — {data.get('company_name', '')}",
                  color="#eee", fontsize=11)

    vol_colours = ["#2a9d5c" if close.iloc[i] >= (close.iloc[i-1] if i > 0 else close.iloc[i])
                   else "#e76f51" for i in range(len(close))]
    ax2.bar(dates, volume, color=vol_colours, width=0.8, alpha=0.8)
    ax2.set_ylabel("Volume", color="#aaa")

    fig.tight_layout()
    return fig


def plot_score_gauge(score_data: dict) -> plt.Figure:
    """Semi-circular composite gauge + sub-score bars."""
    composite = score_data.get("composite", 50)
    tech = score_data.get("technical", 50)
    fund = score_data.get("fundamental", 50)
    mkt  = score_data.get("market", 50)
    signal = score_data.get("signal", "NEUTRAL")

    fig, (ax_gauge, ax_bars) = plt.subplots(1, 2, figsize=(9, 3.5))
    _style_axes(fig, [ax_gauge, ax_bars])

    ax_gauge.set_aspect("equal")
    ax_gauge.axis("off")
    theta_bg = np.linspace(np.pi, 0, 200)
    ax_gauge.plot(np.cos(theta_bg), np.sin(theta_bg), lw=18, color="#222",
                  solid_capstyle="round")
    fraction = composite / 100.0
    theta_sc = np.linspace(np.pi, np.pi - fraction * np.pi, 200)
    arc_color = "#2ecc71" if composite >= 65 else "#f39c12" if composite >= 40 else "#e74c3c"
    ax_gauge.plot(np.cos(theta_sc), np.sin(theta_sc), lw=18, color=arc_color,
                  solid_capstyle="round")
    ax_gauge.text(0, 0.15, f"{composite:.0f}", ha="center", va="center",
                  fontsize=32, fontweight="bold", color="#fff")
    ax_gauge.text(0, -0.20, signal, ha="center", va="center", fontsize=11, color=arc_color)
    ax_gauge.text(0, -0.45, "Heuristic Scorecard", ha="center", va="center",
                  fontsize=8, color="#888")
    ax_gauge.set_xlim(-1.25, 1.25)
    ax_gauge.set_ylim(-0.6, 1.25)

    labels  = ["Technical\n(40%)", "Fundamental\n(40%)", "Market Signal\n(20%)"]
    values  = [tech, fund, mkt]
    colours = ["#3498db", "#9b59b6", "#1abc9c"]
    bars = ax_bars.barh(labels, values, color=colours, height=0.45, alpha=0.85)
    ax_bars.set_xlim(0, 105)
    ax_bars.axvline(65, color="#2ecc71", lw=1.2, linestyle="--", alpha=0.6, label="Attractive ≥ 65")
    ax_bars.axvline(40, color="#e74c3c", lw=1.2, linestyle=":", alpha=0.6, label="Weak < 40")
    for bar, val in zip(bars, values):
        ax_bars.text(val + 1.5, bar.get_y() + bar.get_height() / 2,
                     f"{val:.0f}", va="center", color="#fff", fontsize=9)
    ax_bars.legend(fontsize=7, facecolor="#1a1a2e", labelcolor="#ccc", loc="lower right")
    ax_bars.set_xlabel("Score [0-100]", color="#aaa")
    ax_bars.set_title("Sub-score Breakdown", color="#eee", fontsize=9)

    fig.tight_layout()
    return fig


def plot_pairs(bt: dict, a: str, b: str, beta: float,
               entry_z: float, exit_z: float) -> plt.Figure:
    """Causal z-score + cumulative P&L, with the formation window shaded so the
    out-of-sample segment is visually explicit."""
    z, eq, split = bt["z"], bt["equity"], bt["split"]
    fig, (axz, axe) = plt.subplots(2, 1, figsize=(10, 5),
                                   gridspec_kw={"height_ratios": [3, 2]}, sharex=True)
    _style_axes(fig, [axz, axe])

    split_date = z.index[split] if split < len(z) else z.index[-1]
    for ax in (axz, axe):
        ax.axvspan(z.index[0], split_date, color="#334155", alpha=0.18)
        ax.axvline(split_date, color="#94a3b8", ls="--", lw=1)

    axz.plot(z.index, z.values, color="#4af", lw=1.2)
    axz.axhline(entry_z, color="#e74c3c", ls="--", lw=1)
    axz.axhline(-entry_z, color="#2ecc71", ls="--", lw=1)
    axz.axhline(exit_z, color="#888", ls=":", lw=0.8)
    axz.axhline(-exit_z, color="#888", ls=":", lw=0.8)
    axz.axhline(0, color="#555", lw=0.8)
    axz.set_ylabel("trailing z-score", color="#aaa")
    axz.set_title(f"{a} – {beta:.2f}·{b} spread · shaded = formation (β, pair selection) · "
                  f"right of line = out-of-sample", color="#eee", fontsize=10)

    axe.plot(eq.index, eq.values * 100, color="#2ecc71", lw=1.4)
    axe.axhline(0, color="#555", lw=0.8)
    axe.set_ylabel("cum. P&L (%)", color="#aaa")

    fig.tight_layout()
    return fig


def plot_vol_cone(close: pd.Series, cone: dict, ticker: str,
                  horizon: int, k: float) -> plt.Figure:
    """Last 126 days of price + the √t-widening forward uncertainty cone."""
    px = close.tail(126)
    p0 = float(px.iloc[-1])
    fig, ax = plt.subplots(figsize=(10, 4.6))
    _style_axes(fig, ax)

    future = pd.bdate_range(px.index[-1], periods=horizon + 1)[1:]
    ax.plot(px.index, px.values, color="#cbd5e1", lw=1.6, label=f"{ticker} actual (126d)")
    ax.plot(future, cone["mid"], "--", color="#9ca3af", lw=1.8, label="Base (zero drift)")
    ax.plot(future, cone["upper"], "--", color="#22c55e", lw=1.6,
            label=f"+{k:.1f}σ·√t")
    ax.plot(future, cone["lower"], "--", color="#ef4444", lw=1.6,
            label=f"−{k:.1f}σ·√t")
    ax.fill_between(future, cone["lower"], cone["upper"], color="#60a5fa", alpha=.15)
    ax.axvline(px.index[-1], color="#555", ls=":", lw=.8)
    ax.axhline(p0, color="#555", ls=":", lw=.5)
    ax.set_title(f"{ticker} — {horizon}-day empirical volatility cone "
                 f"(realized σ, √t scaling)", color="#eee", fontsize=11)
    ax.set_ylabel("price ($)", color="#aaa")
    ax.legend(fontsize=8, facecolor=PANEL_BG, edgecolor="#333", labelcolor="#cbd5e1")
    fig.tight_layout()
    return fig


# ═════════════════════════════════════════════════════════════════════════════
# ══ module: ui.py
# ═════════════════════════════════════════════════════════════════════════════

# =============================================================================
#  Gradio UI — presentation layer only. Tab handlers compose the domain
#  modules (market_data, scoring, peers, llm, universe, pairs, scenarios,
#  documents) and render HTML; no financial logic lives here.
#
#  Every number-bearing panel carries a data-provenance badge:
#    LIVE (yfinance/Finnhub) · SYNTHETIC (project dataset) · MODEL (NN/LLM).
# =============================================================================
import math

import gradio as gr
import numpy as np
import pandas as pd


# ── Provenance badges ─────────────────────────────────────────────────────────

_PROV = {
    "live":  ("#22c55e", "📡 LIVE market data (yfinance / Finnhub)"),
    "synth": ("#f59e0b", "🧪 SYNTHETIC dataset fundamentals (project corpus)"),
    "model": ("#a78bfa", "🤖 MODEL output (NN / LLM — not ground truth)"),
    "mixed": ("#60a5fa", "📡 LIVE prices · 🤖 model-scored"),
}


def prov_badge(*kinds) -> str:
    chips = "".join(
        f'<span style="border:1px solid {c};color:{c};border-radius:20px;'
        f'padding:2px 10px;font-size:10.5px;margin-right:6px;">{label}</span>'
        for c, label in (_PROV[k] for k in kinds))
    return f'<div style="margin:2px 0 10px;">{chips}</div>'


# ── Value formatters ─────────────────────────────────────────────────────────

def _af_money(v, prefix="$"):
    try:
        v = float(v)
        if math.isnan(v):
            return "N/A"
    except (TypeError, ValueError):
        return "N/A"
    a, sign = abs(v), ("-" if v < 0 else "")
    for div, suf in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if a >= div:
            return f"{sign}{prefix}{a/div:.2f}{suf}"
    return f"{sign}{prefix}{a:.2f}"


def _af_pct(v):
    try:
        v = float(v)
        if math.isnan(v):
            return "N/A"
    except (TypeError, ValueError):
        return "N/A"
    return f"{v*100:.1f}%"


def _af_ratio(v, suf="x"):
    try:
        v = float(v)
        if math.isnan(v) or v == 0:
            return "N/A"
    except (TypeError, ValueError):
        return "N/A"
    return f"{v:.2f}{suf}"


def _af_price(v):
    try:
        v = float(v)
        if math.isnan(v):
            return "N/A"
    except (TypeError, ValueError):
        return "N/A"
    return f"${v:,.2f}"


def _af_int(v):
    try:
        v = float(v)
        if math.isnan(v):
            return "N/A"
    except (TypeError, ValueError):
        return "N/A"
    return f"{int(v):,}"


def _af_date(ts):
    import datetime
    try:
        if ts is None:
            return "N/A"
        if isinstance(ts, (int, float)):
            return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%d %b %Y")
        return str(ts)[:10]
    except Exception:
        return "N/A"


def _fmt(val, spec="{:.2f}", default="N/A"):
    try:
        if val is None or (isinstance(val, float) and math.isnan(val)):
            return default
        return spec.format(float(val))
    except (TypeError, ValueError):
        return default


# ═════════════════════════════════════════════════════════════════════════════
#  Tab 1 — Analyze Any Stock
# ═════════════════════════════════════════════════════════════════════════════

def _text_peers_html(ticker: str, top_k: int, data: dict) -> str:
    rows = text_peers(ticker, top_k, data=data)
    if not rows:
        return ""
    src = "indexed note embedding" if ticker in _text_tickers else "live-data text descriptor"
    body = "".join(
        f'<tr><td style="color:#93c5fd;padding:3px 10px 3px 0;font-weight:600;">{tk}</td>'
        f'<td style="color:#94a3b8;">{sec}</td>'
        f'<td style="color:#86efac;text-align:right;">{sc:.4f}</td></tr>'
        for tk, sec, sc in rows)
    return (
        '<div style="background:#0e1830;border:1px solid #1a2740;border-radius:10px;'
        'padding:12px 14px;margin-top:8px;">'
        '<div style="color:#a78bfa;font-weight:700;font-size:13px;">🧬 Similar by Research Narrative</div>'
        f'<div style="color:#64748b;font-size:11px;margin:2px 0 8px;">Winning text embeddings (winner.json) — FAISS cosine '
        f'over the dataset\'s note-text ticker index. Query: <i>{src}</i>. '
        'Complements the live-profile peers above.</div>'
        '<table style="width:100%;font-size:13px;border-collapse:collapse;">'
        '<tr style="color:#64748b;font-size:11px;"><td>Ticker</td><td>Sector</td>'
        '<td style="text-align:right;">Cosine</td></tr>'
        f'{body}</table></div>'
    )


def tab_analyze(ticker_input: str, top_k: int):
    """Full analysis pipeline for any ticker.

    Generator: everything except the LLM note is ready in ~2 s, while the note
    (a remote Mistral-7B API call) can take several seconds — so the
    fast panels are yielded immediately with a "drafting…" placeholder and the
    note streams in when it lands, instead of blanking the whole tab."""
    ticker = (ticker_input or "").upper().strip()
    if not ticker:
        yield ("Please enter a ticker symbol.", "", "", None, None, None, "")
        return

    # 1y of history so the 52-week range, 6-month return and beta are real
    data = fetch_live_data(ticker, period="1y")
    if data.get("error"):
        yield (f"❌ Error fetching {ticker}: {data['error']}", "", "", None, None, None, "")
        return

    score_data = compute_composite_score(data)
    peers_df   = find_live_peers(data, top_k=int(top_k))
    price_fig  = plot_price_chart(data)
    gauge_fig  = plot_score_gauge(score_data)

    composite = score_data["composite"]
    signal    = score_data["signal"]
    band_col  = "#2ecc71" if composite >= 65 else "#f39c12" if composite >= 40 else "#e74c3c"
    pre_p_tag = " <small>(Pre-Profit)</small>" if data.get("is_pre_profit") else ""
    sector    = data.get("sector", "Unknown")
    sec_color = SECTOR_COLORS.get(sector, "#999")

    score_html = f"""{prov_badge("live")}
<div style="background:#1a1a2e;border-radius:10px;padding:16px;margin:4px 0;">
  <h2 style="color:#4af;margin:0 0 6px;">{ticker} — {data.get('company_name', ticker)}{pre_p_tag}</h2>
  <span style="background:{sec_color};color:#fff;border-radius:4px;padding:2px 8px;font-size:12px;">{sector}</span>
  <span style="margin-left:10px;font-size:14px;color:#aaa;">
    Price: <b style="color:#fff;">${data.get('price', 0):.2f}</b>
  </span>
  <div style="margin-top:12px;display:flex;align-items:center;gap:20px;">
    <div style="font-size:48px;font-weight:bold;color:{band_col};">{composite:.0f}</div>
    <div>
      <div style="font-size:22px;font-weight:bold;color:{band_col};">{signal}</div>
      <div style="font-size:11px;color:#777;">Heuristic scorecard /100 — a transparent
        rule-based rubric, <b>not</b> a validated predictive signal</div>
      <div style="font-size:11px;color:#777;">40% Technical · 40% Fundamental · 20% Market Signal
        ({score_data.get('market_src', 'n/a')})</div>
    </div>
  </div>
</div>"""

    td, fd = score_data["tech_details"], score_data["fund_details"]

    def _row(k, v):
        return (f'<tr><td style="color:#888;padding:3px 8px 3px 0;">{k}</td>'
                f'<td style="color:#fff;font-weight:500;">{v}</td></tr>')

    beta_s   = _fmt(data.get("beta"), "{:.2f}")
    atr_s    = _fmt(data.get("atr_14"), "${:.2f}")
    low52_s  = _fmt(data.get("price_52w_low"), "${:.2f}")
    high52_s = _fmt(data.get("price_52w_high"), "${:.2f}")
    r6m_s    = _fmt(data.get("pct_change_6m"), "{:+.1f}%")

    metrics_html = f"""
<div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:4px 0;">
  <div style="background:#1a1a2e;border-radius:8px;padding:12px;">
    <h4 style="color:#3498db;margin:0 0 8px;">📈 Technical Signals
      <span style="float:right;font-size:11px;color:#888;">Score: {score_data['technical']:.0f}/100</span>
    </h4>
    <table style="width:100%;font-size:13px;">{''.join(_row(k, v) for k, v in td.items())}</table>
  </div>
  <div style="background:#1a1a2e;border-radius:8px;padding:12px;">
    <h4 style="color:#9b59b6;margin:0 0 8px;">💼 Fundamentals
      <span style="float:right;font-size:11px;color:#888;">Score: {score_data['fundamental']:.0f}/100</span>
    </h4>
    <table style="width:100%;font-size:13px;">{''.join(_row(k, v) for k, v in fd.items())}</table>
  </div>
</div>
<div style="background:#1a1a2e;border-radius:8px;padding:10px;margin-top:8px;font-size:12px;">
  <span style="color:#aaa;">Beta:</span> <b>{beta_s}</b>
  &nbsp;|&nbsp; <span style="color:#aaa;">ATR-14:</span> <b>{atr_s}</b>
  &nbsp;|&nbsp; <span style="color:#aaa;">52W Range:</span> <b>{low52_s} – {high52_s}</b>
  &nbsp;|&nbsp; <span style="color:#aaa;">6M Return:</span> <b>{r6m_s}</b>
</div>"""

    text_peers = _text_peers_html(ticker, int(top_k), data)

    # 1st yield: all fast panels, note still drafting
    drafting = ("#### 🤖 AI Analyst Note — generating\n\n"
                "✍️ Drafting the analyst note … everything above is already live.")
    yield score_html, metrics_html, drafting, price_fig, gauge_fig, peers_df, text_peers

    # 2nd yield: the note, headed by the tier that actually wrote it —
    # template output must never masquerade as an LLM's
    note, note_tier = generate_analyst_note(data, score_data)
    note_out = f"#### 🤖 AI Analyst Note — {note_tier}\n\n{note}"
    yield score_html, metrics_html, note_out, price_fig, gauge_fig, peers_df, text_peers


# ═════════════════════════════════════════════════════════════════════════════
#  Tab 2 — Universe & Factor Screener (dataset-backed, instant)
# ═════════════════════════════════════════════════════════════════════════════

def tab_universe_screen(w_value, w_quality, w_momentum, sectors, sector_neutral, top_n):
    return factor_screen(w_value, w_quality, w_momentum, sectors,
                                  sector_neutral=bool(sector_neutral), top_n=int(top_n))


def tab_universe_deepdive(w_value, w_quality, w_momentum, sectors, sector_neutral, top_n):
    """Full live Analyst-Terminal dossier on the #1 factor-ranked ticker."""
    top = factor_screen(w_value, w_quality, w_momentum, sectors,
                                 sector_neutral=bool(sector_neutral), top_n=1)
    if "Ticker" not in top.columns or top.empty:
        return ("<div style='color:#ef4444;padding:12px;'>No ticker to deep-dive.</div>", None, "")
    ticker = str(top.iloc[0]["Ticker"])
    report, fig, news = tab_dossier(ticker)
    banner = (f"<div style='background:linear-gradient(90deg,rgba(251,191,36,0.12),transparent);"
              f"border-left:3px solid #fbbf24;border-radius:4px;padding:8px 12px;margin-bottom:10px;"
              f"color:#fde68a;font-weight:700;'>🔬 Deep-dive — #1 factor pick: {ticker}</div>")
    return banner + report, fig, news


# ═════════════════════════════════════════════════════════════════════════════
#  Tab 3 — Analyst Terminal
# ═════════════════════════════════════════════════════════════════════════════

def _metric_card(title: str, color: str, rows: list) -> str:
    body = "".join(
        f'<tr><td style="color:#94a3b8;padding:2px 10px 2px 0;white-space:nowrap;">{k}</td>'
        f'<td style="color:#e2e8f0;font-weight:600;text-align:right;">{v}</td></tr>'
        for k, v in rows)
    return (
        '<div style="background:#0e1830;border:1px solid #1a2740;border-radius:10px;padding:12px 14px;">'
        f'<div style="color:{color};font-weight:700;font-size:12.5px;margin-bottom:6px;'
        f'text-transform:uppercase;letter-spacing:.04em;">{title}</div>'
        f'<table style="width:100%;font-size:12.5px;border-collapse:collapse;">{body}</table></div>')


def _ret_pill(label: str, val) -> str:
    if val is None or (isinstance(val, float) and math.isnan(val)):
        txt, color = "N/A", "#64748b"
    else:
        color = "#22c55e" if val >= 0 else "#ef4444"
        txt = f"{val:+.1f}%"
    return (
        '<div style="background:#0e1830;border:1px solid #1a2740;border-radius:8px;'
        'padding:8px 4px;text-align:center;min-width:64px;">'
        f'<div style="color:#64748b;font-size:11px;">{label}</div>'
        f'<div style="color:{color};font-weight:700;font-size:14px;">{txt}</div></div>')


def _build_news_html(news: list, ticker: str) -> str:
    items = []
    for it in (news or []):
        if not isinstance(it, dict):
            continue
        c = it.get("content", it)
        title = c.get("title") or it.get("title")
        if not title:
            continue
        pub = (c.get("provider", {}) or {}).get("displayName") or it.get("publisher") or ""
        url = ((c.get("canonicalUrl", {}) or {}).get("url")
               or (c.get("clickThroughUrl", {}) or {}).get("url")
               or it.get("link") or "#")
        when = _af_date(c.get("pubDate") or it.get("providerPublishTime"))
        items.append(
            f'<a href="{url}" target="_blank" style="text-decoration:none;">'
            f'<div style="background:#0e1830;border:1px solid #1a2740;border-radius:8px;'
            f'padding:10px 12px;margin-bottom:6px;">'
            f'<div style="color:#dbeafe;font-size:13px;font-weight:600;">{title}</div>'
            f'<div style="color:#64748b;font-size:11px;margin-top:3px;">{pub} · {when}</div>'
            f'</div></a>')
    if not items:
        return ('<div style="color:#64748b;font-size:13px;padding:8px;">'
                f'No recent news available for {ticker}.</div>')
    return ('<div style="color:#93c5fd;font-weight:700;font-size:13px;margin:6px 0;">'
            '📰 Recent News</div>' + "".join(items))


def tab_dossier(ticker_input: str) -> tuple:
    """Full analyst research dossier for any ticker."""
    ticker = (ticker_input or "").upper().strip()
    if not ticker:
        return ("<div style='color:#94a3b8;padding:12px;'>Enter a ticker symbol.</div>", None, "")

    d = fetch_analyst_data(ticker)
    if d.get("error"):
        return (f"<div style='color:#ef4444;padding:12px;'>❌ {d['error']}</div>", None, "")

    merged = d.get("merged") or {}
    hist   = d.get("history")
    g      = merged.get

    name  = g("longName") or g("shortName") or ticker
    price = g("currentPrice") or g("regularMarketPrice")
    tmean = g("targetMeanPrice")
    try:
        upside = (float(tmean) / float(price) - 1) * 100 if price and tmean else None
    except (TypeError, ValueError, ZeroDivisionError):
        upside = None

    daychg = None
    if hist is not None and not hist.empty and len(hist) >= 2:
        c = hist["Close"]
        daychg = (float(c.iloc[-1]) / float(c.iloc[-2]) - 1) * 100
    dc_color = "#22c55e" if (daychg or 0) >= 0 else "#ef4444"
    dc_txt   = f"{daychg:+.2f}%" if daychg is not None else "—"

    sector   = g("sector") or "—"
    industry = g("industry") or "—"
    exch     = g("exchange") or g("fullExchangeName") or ""
    header = (
        prov_badge("live") +
        '<div style="background:linear-gradient(135deg,#0c1d3a,#11162e);border:1px solid #1e3050;'
        'border-radius:12px;padding:16px 18px;margin-bottom:12px;">'
        f'<div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:10px;">'
        f'<div><div style="color:#60a5fa;font-size:20px;font-weight:800;">{ticker} · {name}</div>'
        f'<div style="color:#94a3b8;font-size:12px;margin-top:2px;">{sector} › {industry}'
        f'{" · " + exch if exch else ""}</div></div>'
        f'<div style="text-align:right;"><div style="color:#fff;font-size:22px;font-weight:800;">'
        f'{_af_price(price)}</div><div style="color:{dc_color};font-size:13px;font-weight:600;">'
        f'{dc_txt} today</div></div></div></div>')

    cards = [
        _metric_card("Valuation", "#60a5fa", [
            ("Market Cap",    _af_money(g("marketCap"))),
            ("Enterprise V.", _af_money(g("enterpriseValue"))),
            ("Trailing P/E",  _af_ratio(g("trailingPE"))),
            ("Forward P/E",   _af_ratio(g("forwardPE"))),
            ("PEG",           _af_ratio(g("trailingPegRatio") or g("pegRatio"))),
            ("Price/Sales",   _af_ratio(g("priceToSalesTrailing12Months"))),
            ("Price/Book",    _af_ratio(g("priceToBook"))),
            ("EV/EBITDA",     _af_ratio(g("enterpriseToEbitda"))),
            ("EV/Revenue",    _af_ratio(g("enterpriseToRevenue"))),
        ]),
        _metric_card("Profitability & Margins", "#a78bfa", [
            ("Gross Margin",  _af_pct(g("grossMargins"))),
            ("Operating Mgn", _af_pct(g("operatingMargins"))),
            ("EBITDA Margin", _af_pct(g("ebitdaMargins"))),
            ("Net Margin",    _af_pct(g("profitMargins"))),
            ("ROE",           _af_pct(g("returnOnEquity"))),
            ("ROA",           _af_pct(g("returnOnAssets"))),
        ]),
        _metric_card("Growth", "#34d399", [
            ("Revenue Growth YoY", _af_pct(g("revenueGrowth"))),
            ("Earnings Growth",    _af_pct(g("earningsGrowth"))),
            ("Qtrly Earn. Growth", _af_pct(g("earningsQuarterlyGrowth"))),
            ("Revenue / Share",    _af_price(g("revenuePerShare"))),
        ]),
        _metric_card("Financial Health", "#f59e0b", [
            ("Revenue (TTM)",  _af_money(g("totalRevenue"))),
            ("Net Income",     _af_money(g("netIncomeToCommon"))),
            ("EBITDA",         _af_money(g("ebitda"))),
            ("Free Cash Flow", _af_money(g("freeCashflow"))),
            ("Total Cash",     _af_money(g("totalCash"))),
            ("Total Debt",     _af_money(g("totalDebt"))),
            ("Debt/Equity",    _af_ratio(g("debtToEquity"), suf="")),
            ("Current Ratio",  _af_ratio(g("currentRatio"), suf="")),
            ("Quick Ratio",    _af_ratio(g("quickRatio"), suf="")),
        ]),
        _metric_card("Per-Share & Dividends", "#22d3ee", [
            ("EPS (TTM)",      _af_price(g("trailingEps"))),
            ("EPS (Fwd)",      _af_price(g("forwardEps"))),
            ("Book Value/Sh",  _af_price(g("bookValue"))),
            ("Dividend Rate",  _af_price(g("dividendRate"))),
            ("Dividend Yield", _af_pct(g("dividendYield"))),
            ("Payout Ratio",   _af_pct(g("payoutRatio"))),
            ("5y Avg Yield",   _af_ratio(g("fiveYearAvgDividendYield"), suf="%")),
            ("Ex-Div Date",    _af_date(g("exDividendDate"))),
        ]),
        _metric_card("Analyst Consensus", "#fb7185", [
            ("Recommendation",   str(g("recommendationKey") or "N/A").upper()),
            ("Rec. Score (1-5)", _af_ratio(g("recommendationMean"), suf="")),
            ("# Analysts",       _af_int(g("numberOfAnalystOpinions"))),
            ("Target Mean",      _af_price(tmean)),
            ("Target High",      _af_price(g("targetHighPrice"))),
            ("Target Low",       _af_price(g("targetLowPrice"))),
            ("Upside to Mean",   f"{upside:+.1f}%" if upside is not None else "N/A"),
        ]),
        _metric_card("Ownership & Short Interest", "#c084fc", [
            ("Institutions %", _af_pct(g("heldPercentInstitutions"))),
            ("Insiders %",     _af_pct(g("heldPercentInsiders"))),
            ("Short % Float",  _af_pct(g("shortPercentOfFloat"))),
            ("Short Ratio",    _af_ratio(g("shortRatio"), suf="")),
            ("Shares Short",   _af_money(g("sharesShort"), prefix="")),
            ("Shares Out",     _af_money(g("sharesOutstanding"), prefix="")),
            ("Float",          _af_money(g("floatShares"), prefix="")),
        ]),
        _metric_card("Risk & Technical Levels", "#94a3b8", [
            ("Beta",        _af_ratio(g("beta"), suf="")),
            ("52W High",    _af_price(g("fiftyTwoWeekHigh"))),
            ("52W Low",     _af_price(g("fiftyTwoWeekLow"))),
            ("50-Day Avg",  _af_price(g("fiftyDayAverage"))),
            ("200-Day Avg", _af_price(g("twoHundredDayAverage"))),
            ("Avg Volume",  _af_money(g("averageVolume"), prefix="")),
        ]),
    ]
    grid = ('<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(225px,1fr));'
            'gap:10px;">' + "".join(cards) + "</div>")

    rets = horizon_returns(hist)
    pills = "".join(_ret_pill(k, rets.get(k)) for k in ["1W", "1M", "3M", "6M", "YTD", "1Y"])
    ret_strip = (
        '<div style="margin:12px 0 4px;"><div style="color:#93c5fd;font-weight:700;'
        'font-size:13px;margin-bottom:6px;">📈 Trailing Returns</div>'
        f'<div style="display:flex;gap:8px;flex-wrap:wrap;">{pills}</div></div>')

    summary = g("longBusinessSummary")
    summ_html = ""
    if summary:
        emp = g("fullTimeEmployees")
        country = g("country") or ""
        web = g("website") or ""
        meta = " · ".join(x for x in [
            f"{_af_int(emp)} employees" if emp else "", country,
            f'<a href="{web}" target="_blank" style="color:#60a5fa;">{web}</a>' if web else "",
        ] if x)
        summ_html = (
            '<div style="background:#0e1830;border:1px solid #1a2740;border-radius:10px;'
            'padding:12px 14px;margin-top:12px;">'
            '<div style="color:#93c5fd;font-weight:700;font-size:13px;margin-bottom:6px;">'
            '🏢 Company Profile</div>'
            f'<div style="color:#cbd5e1;font-size:12.5px;line-height:1.55;">'
            f'{summary[:700]}{"…" if len(summary) > 700 else ""}</div>'
            f'<div style="color:#64748b;font-size:11px;margin-top:8px;">{meta}</div></div>')

    notice = ""
    if not d.get("info_ok"):
        notice = (
            '<div style="background:rgba(245,158,11,0.10);border-left:3px solid #f59e0b;'
            'border-radius:4px;padding:8px 12px;margin-bottom:10px;color:#fcd34d;font-size:12px;">'
            '⚠️ Yahoo\'s fundamentals feed is rate-limited right now — price, returns, 52-week range, '
            'moving averages and beta are shown from live history; valuation/analyst fields may read N/A. '
            'Retry in a moment.</div>')
    else:
        # partial coverage: Yahoo answered but with a reduced field set (common from
        # cloud/shared IPs). Count the gaps and say exactly how to fill them.
        na_count = grid.count(">N/A<")
        if na_count >= 8:
            hint = (" Add a free <b>FINNHUB_KEY</b> secret to fill most of them from Finnhub."
                    if not FINNHUB_KEY else
                    " Yahoo returned a reduced field set for this request — retrying in a moment usually restores them.")
            notice = (
                '<div style="background:rgba(96,165,250,0.08);border-left:3px solid #60a5fa;'
                'border-radius:4px;padding:8px 12px;margin-bottom:10px;color:#93c5fd;font-size:12px;">'
                f'ℹ️ {na_count} fields are unavailable from the current data sources — '
                'N/A always means "source unavailable", never zero.' + hint + '</div>')

    report_html = header + notice + grid + ret_strip + summ_html
    news_html   = _build_news_html(d.get("news"), ticker)
    price_fig   = (plot_price_chart({"history": hist, "ticker": ticker, "company_name": name})
                   if hist is not None and not hist.empty else None)
    return report_html, price_fig, news_html


# ═════════════════════════════════════════════════════════════════════════════
#  Tab 4 — Document Research
# ═════════════════════════════════════════════════════════════════════════════

def tab_document(text, file_obj=None):
    """FinBERT + in-domain sentiment on pasted/uploaded text, plus AI brief."""
    if file_obj:
        ftext = read_document_file(file_obj)
        if ftext and len(ftext.strip()) > len((text or "").strip()):
            text = ftext
    text = (text or "").strip()
    if len(text) < 15:
        return ("<div style='color:#94a3b8;padding:12px;'>Paste or upload at least a sentence "
                "or two of research, news, or filing text.</div>", "", "")
    try:
        clf = get_finbert()
    except Exception as e:
        return (f"<div style='color:#ef4444;padding:12px;'>Classifier unavailable ({e}).</div>", "", "")

    sents, truncated = split_sentences(text)
    try:
        rows = score_sentences(clf, sents)
    except Exception as e:
        return (f"<div style='color:#ef4444;padding:12px;'>Classification failed ({e}).</div>", "", "")

    LC = LABEL_COLOR
    n = len(rows)
    pos = sum(r["signed"] for r in rows if r["signed"] > 0)
    neg = -sum(r["signed"] for r in rows if r["signed"] < 0)
    net = (pos - neg) / n
    n_bull = sum(1 for r in rows if r["label"] == "Bullish")
    n_bear = sum(1 for r in rows if r["label"] == "Bearish")
    n_neut = n - n_bull - n_bear
    overall = "Bullish" if net > 0.10 else "Bearish" if net < -0.10 else "Neutral"
    color = LC[overall]
    strength = ("Strong" if abs(net) > 0.40 else "Moderate" if abs(net) > 0.15 else "Weak / Mixed")
    tickers = detect_tickers(text)
    words = len(text.split())

    tick_html = ""
    if tickers:
        chips = " ".join(
            f'<span style="background:#1e3050;color:#93c5fd;border-radius:4px;'
            f'padding:2px 8px;font-size:12px;margin-right:4px;">{t}</span>' for t in tickers[:12])
        tick_html = (f'<div style="margin-top:10px;color:#64748b;font-size:12px;">'
                     f'Tickers detected (try them in the Analyze tab): {chips}</div>')

    trunc_html = ""
    if truncated:
        trunc_html = (f'<div style="color:#f59e0b;font-size:11.5px;margin-top:8px;">'
                      f'⚠️ Long document: scored the first {MAX_SENTENCES} sentences '
                      f'(perf guard); the brief uses the strongest of those.</div>')

    header = (
        prov_badge("model") +
        '<div style="background:linear-gradient(135deg,#0c1d3a,#11162e);border:1px solid #1e3050;'
        'border-radius:12px;padding:18px;margin-bottom:12px;">'
        '<div style="color:#64748b;font-size:12px;text-transform:uppercase;letter-spacing:.05em;">'
        'Document Sentiment — FinBERT (ProsusAI/finbert)</div>'
        '<div style="display:flex;align-items:center;gap:14px;margin-top:6px;flex-wrap:wrap;">'
        f'<div style="font-size:32px;font-weight:800;color:{color};">{overall.upper()}</div>'
        f'<div style="background:{color}22;color:{color};border:1px solid {color};border-radius:6px;'
        f'padding:3px 10px;font-size:13px;font-weight:700;">{strength} conviction</div>'
        f'<div style="color:#94a3b8;font-size:13px;">net polarity <b style="color:{color};">{net:+.2f}</b> '
        f'· {words:,} words · {n} sentences</div></div>'
        '<div style="display:flex;height:12px;border-radius:6px;overflow:hidden;margin-top:12px;background:#0e1830;">'
        f'<div style="width:{n_bull/n*100:.0f}%;background:#22c55e;"></div>'
        f'<div style="width:{n_neut/n*100:.0f}%;background:#f59e0b;"></div>'
        f'<div style="width:{n_bear/n*100:.0f}%;background:#ef4444;"></div></div>'
        '<div style="display:flex;justify-content:space-between;color:#64748b;font-size:11px;margin-top:4px;">'
        f'<span style="color:#22c55e;">{n_bull} bullish</span>'
        f'<span style="color:#f59e0b;">{n_neut} neutral</span>'
        f'<span style="color:#ef4444;">{n_bear} bearish</span></div>'
        f'{tick_html}{trunc_html}</div>')

    # Our in-domain model + agreement read (provenance disclosed inline)
    _idx2lab = {0: "Bearish", 1: "Neutral", 2: "Bullish"}
    ipred, iname, iprov = get_indomain()
    if ipred is not None:
        try:
            iv = ipred(text)
            io = int(np.argmax(iv))
            ilab = _idx2lab[io]
            ic = LC[ilab]
            bars = "".join(
                f'<span style="color:{LC[_idx2lab[k]]};font-size:13px;margin-right:12px;">'
                f'{_idx2lab[k]} <b>{iv[k]*100:.0f}%</b></span>' for k in (2, 1, 0))
            agree = (ilab == overall)
            vcol = "#22c55e" if agree else "#f59e0b"
            verdict = (f'✅ <b>Agreement</b> — our in-domain model and FinBERT both read this as '
                       f'<b>{overall}</b>.' if agree else
                       f'⚠️ <b>Divergence</b> — our model says <b>{ilab}</b>, FinBERT says '
                       f'<b>{overall}</b>. Worth a human read.')
            indomain_html = (
                '<div style="background:linear-gradient(135deg,#101a32,#0c1326);border:1px solid #1e3050;'
                'border-radius:12px;padding:14px 18px;margin-bottom:10px;">'
                '<div style="color:#64748b;font-size:12px;text-transform:uppercase;letter-spacing:.05em;">'
                f'🤖 Our model — {iname}</div>'
                f'<div style="font-size:24px;font-weight:800;color:{ic};margin:4px 0;">{ilab.upper()}</div>'
                f'<div>{bars}</div>'
                f'<div style="margin-top:8px;color:{vcol};font-size:13px;">{verdict}</div>'
                f'<div style="margin-top:6px;color:#64748b;font-size:11px;">Provenance: {iprov} — '
                'agreement with FinBERT is a consistency check between models, not independent '
                'validation on real market text.</div></div>')
            header = indomain_html + header
        except Exception as e:
            print("[documents] in-domain predict failed:", e)

    takeaways = sorted(rows, key=lambda r: -abs(r["signed"]))[:3]
    tk_body = "".join(
        f'<div style="border-left:3px solid {LC[r["label"]]};background:#0e1830;'
        f'border-radius:6px;padding:8px 12px;margin:6px 0;color:#dbeafe;font-size:13px;line-height:1.5;">'
        f'{r["s"]} <span style="color:{LC[r["label"]]};font-size:11px;font-weight:700;">'
        f'· {r["label"]} {r["conf"]*100:.0f}%</span></div>' for r in takeaways)

    full_body = "".join(
        f'<div style="border-left:3px solid {LC[r["label"]]};background:#0b1422;'
        f'border-radius:4px;padding:6px 10px;margin:4px 0;color:#cbd5e1;font-size:12.5px;line-height:1.45;">'
        f'<span style="color:{LC[r["label"]]};font-size:10px;font-weight:700;">'
        f'{r["label"][:4].upper()}</span>&nbsp; {r["s"]}</div>' for r in rows)

    summary_sents = extract_summary([r["s"] for r in rows])
    summary_html = (
        '<div style="color:#93c5fd;font-weight:700;font-size:13px;margin:6px 0;">📝 Summary</div>'
        '<div style="background:#0e1830;border:1px solid #1a2740;border-radius:8px;padding:10px 12px;'
        f'color:#dbeafe;font-size:13px;line-height:1.6;">{" ".join(summary_sents)}</div>')

    signals = detect_signals(text)
    money, pcts = extract_figures(text)
    sig_chips = "".join(
        f'<span style="background:#1e3050;color:#c7d2fe;border-radius:5px;padding:3px 9px;'
        f'font-size:12px;margin:3px;display:inline-block;">{s}</span>' for s in signals)
    fig_chips = "".join(
        f'<span style="background:#0b2a1a;color:#86efac;border:1px solid #14532d;border-radius:5px;'
        f'padding:2px 8px;font-size:12px;margin:3px;display:inline-block;">{x}</span>'
        for x in (money + pcts))
    matters = ('<div style="color:#93c5fd;font-weight:700;font-size:13px;margin:14px 0 6px;">'
               '💡 What matters</div>'
               '<div style="background:#0e1830;border:1px solid #1a2740;border-radius:8px;padding:10px 12px;">')
    if signals:
        matters += ('<div style="color:#64748b;font-size:11px;text-transform:uppercase;letter-spacing:.04em;">'
                    f'Event signals</div><div style="margin:4px 0 8px;">{sig_chips}</div>')
    if money or pcts:
        matters += ('<div style="color:#64748b;font-size:11px;text-transform:uppercase;letter-spacing:.04em;">'
                    f'Key figures</div><div style="margin-top:4px;">{fig_chips}</div>')
    if not signals and not (money or pcts):
        matters += '<div style="color:#64748b;font-size:12px;">No explicit figures or event signals detected.</div>'
    matters += '</div>'

    detail = (
        summary_html + matters +
        '<div style="color:#93c5fd;font-weight:700;font-size:13px;margin:14px 0 6px;">🎯 Key takeaways</div>'
        f'{tk_body}'
        f'<div style="color:#93c5fd;font-weight:700;font-size:13px;margin:14px 0 6px;">'
        f'📋 Sentence-by-sentence ({n})</div>'
        f'<div style="max-height:320px;overflow-y:auto;padding-right:4px;">{full_body}</div>')

    brief = research_brief(text, overall, net, tickers, takeaways, rows)
    return header, detail, brief


# ═════════════════════════════════════════════════════════════════════════════
#  Tab 5 — Pairs Trading (out-of-sample)
# ═════════════════════════════════════════════════════════════════════════════

def tab_pairs(ticker_a, ticker_b="", lookback=504, entry_z=2.0):
    """Cointegration-screened pairs stat-arb with a split-sample OOS backtest."""
    exit_z, tc_bps = 0.5, 10.0
    a = (ticker_a or "").upper().strip()
    if not a:
        return ("<div style='color:#94a3b8;padding:12px;'>Enter a ticker.</div>", None, "")

    pa = price_history(a, "2y")
    if pa is None or len(pa) < 150:
        return (f"<div style='color:#ef4444;padding:12px;'>Not enough price history for {a}.</div>",
                None, "")

    # Candidate pool: user-named hedge leg, else live-profile peers re-screened on price
    b = (ticker_b or "").upper().strip()
    if b:
        cand_names = [b]
    else:
        cand_names = []
        try:
            d0 = fetch_live_data(a, period="3mo")
            pf = find_live_peers(d0, top_k=8) if not d0.get("error") else None
            if pf is not None and "Ticker" in pf.columns and len(pf):
                cand_names = [str(t).upper() for t in pf["Ticker"].tolist()]
        except Exception:
            cand_names = []
    cand_names = [c for c in dict.fromkeys(cand_names) if c and c != a]
    if not cand_names:
        return (f"<div style='color:#ef4444;padding:12px;'>Could not find a candidate hedge leg "
                f"for {a}. Enter a second ticker manually.</div>", None, "")

    candidates = {c: price_history(c, "2y") for c in cand_names}
    sel = select_hedge_leg(pa, candidates, int(lookback))
    if sel is None:
        return (f"<div style='color:#ef4444;padding:12px;'>Not enough overlapping history to pair "
                f"{a} with any candidate. Enter a second ticker manually.</div>", None, "")

    b, M = sel
    px, split, beta, corr, adf_form = M["px"], M["split"], M["beta"], M["corr"], M["adf_form"]
    cointegrated = adf_form < COINT_CRIT

    bt = split_sample_backtest(px, beta, split, entry_z=float(entry_z),
                                         exit_z=exit_z, tc_bps=tc_bps)
    oos, form = bt["oos"], bt["form"]
    z_now = bt["z_now"]
    half_life = ou_half_life(bt["spread"].iloc[:split])

    # Current signal from the causal trailing z
    if not np.isfinite(z_now):
        sig, act, col = "N/A", "Not enough recent data for a trailing z-score", "#94a3b8"
    elif z_now > entry_z:
        sig, act, col = "SHORT SPREAD", f"Short {a} · Long {b}", "#ef4444"
    elif z_now < -entry_z:
        sig, act, col = "LONG SPREAD", f"Long {a} · Short {b}", "#22c55e"
    elif abs(z_now) < exit_z:
        sig, act, col = "FLAT", "Spread near its trailing mean — no position", "#f59e0b"
    else:
        sig, act, col = "HOLD", "Inside bands — wait for a wider divergence", "#f59e0b"
    if not cointegrated:
        sig, act, col = "NO TRADE", "Formation spread is not cointegrated — not a valid stat-arb pair", "#94a3b8"

    # Guardrails
    weak_corr  = abs(corr) < 0.5
    few_trades = oos["trades"] < 3
    short_oos  = oos["n_days"] < MIN_OOS_BARS
    low_conf   = (not cointegrated) or weak_corr or few_trades or short_oos
    warn_items = []
    if not cointegrated:
        warn_items.append(
            f"Formation-window spread fails the Engle–Granger test (ADF t-stat {adf_form:.2f}, "
            f"needs &lt; {COINT_CRIT}). No stable long-run relationship — the spread may never revert.")
    if weak_corr:
        warn_items.append(
            f"Formation return correlation is only {corr:.2f} — the legs barely co-move; weak hedge.")
    if few_trades:
        warn_items.append(
            f"Only {oos['trades']} out-of-sample position change(s) — too few for the stats to be meaningful.")
    if short_oos:
        warn_items.append(f"Out-of-sample window is only {oos['n_days']} bars.")
    warn_html = ""
    if warn_items:
        lis = "".join(f"<li>{w}</li>" for w in warn_items)
        warn_html = ('<div style="background:rgba(239,68,68,0.10);border:1px solid #7f1d1d;border-radius:10px;'
                     'padding:10px 14px;margin-bottom:12px;color:#fca5a5;font-size:12.5px;line-height:1.5;">'
                     '<b>⚠️ Low-confidence pair — read before trusting the numbers:</b>'
                     f'<ul style="margin:6px 0 0 18px;padding:0;">{lis}</ul></div>')

    hl_s = f"{half_life:.0f} days" if np.isfinite(half_life) and half_life > 0 else "n/a"
    coint_badge = ('<span style="color:#22c55e;">✓ cointegrated (formation)</span>' if cointegrated
                   else '<span style="color:#ef4444;">✗ not cointegrated (formation)</span>')
    sel_note = (f"Hedge leg {b} selected on the FORMATION window only (correlation + Engle–Granger)"
                if not ticker_b else f"Hedge leg {b} supplied by user")
    signal_html = (
        prov_badge("live") + warn_html +
        '<div style="background:linear-gradient(135deg,#0c1d3a,#11162e);border:1px solid #1e3050;'
        'border-radius:12px;padding:16px 18px;margin-bottom:12px;">'
        f'<div style="color:#64748b;font-size:12px;text-transform:uppercase;letter-spacing:.05em;">'
        f'Pairs Stat-Arb · {a} vs {b} · look-ahead-free</div>'
        '<div style="display:flex;align-items:center;gap:16px;margin-top:6px;flex-wrap:wrap;">'
        f'<div style="font-size:26px;font-weight:800;color:{col};">{sig}</div>'
        f'<div style="color:{col};font-weight:600;">{act}</div></div>'
        f'<div style="color:#94a3b8;font-size:13px;margin-top:8px;">'
        f'trailing z <b style="color:{col};">{z_now:+.2f}</b> · '
        f'formation corr {corr:.2f} · hedge β {beta:.2f} (frozen at formation) · '
        f'half-life {hl_s} · ADF {adf_form:.2f} {coint_badge}</div>'
        '<div style="color:#64748b;font-size:11px;margin-top:6px;">'
        f'{sel_note}. z-score = trailing {ROLL_Z_WIN}-day window, shifted one bar (causal). '
        f'Bands: entry ±{float(entry_z):.1f}σ · exit ±{exit_z:.1f}σ · positions execute next bar.</div>'
        '</div>')

    fig = plot_pairs(bt, a, b, beta, float(entry_z), exit_z)

    ci = bt["sharpe_ci90"]
    ci_s = f"[{ci[0]:+.2f}, {ci[1]:+.2f}]" if ci else "n/a"
    sh_col = "#64748b" if low_conf else ("#22c55e" if (oos["sharpe"] or 0) > 0 else "#ef4444")
    val_col = "#64748b" if low_conf else "#e2e8f0"
    lc_banner = (
        '<div style="background:rgba(148,163,184,0.12);border:1px solid #334155;border-radius:6px;'
        'padding:6px 10px;margin-bottom:8px;color:#94a3b8;font-size:11.5px;line-height:1.45;">'
        '⚠️ Low-confidence: see the warnings above — these figures are not statistically meaningful.'
        '</div>') if low_conf else ""
    stats_html = (
        '<div style="background:#0e1830;border:1px solid #1a2740;border-radius:10px;padding:12px 14px;">'
        '<div style="color:#93c5fd;font-weight:700;font-size:13px;margin-bottom:8px;">'
        f'🧪 OUT-OF-SAMPLE backtest — trading window only ({oos["n_days"]} bars after the '
        f'{form["n_days"]}-bar formation window; net of {tc_bps:.0f} bps/side)</div>'
        + lc_banner +
        '<table style="width:100%;font-size:13px;border-collapse:collapse;">'
        f'<tr><td style="color:#94a3b8;">OOS spread P&amp;L</td>'
        f'<td style="text-align:right;color:{val_col};">{oos["total_pct"]:+.1f}%</td>'
        f'<td style="color:#94a3b8;padding-left:18px;">OOS Sharpe (ann.)</td>'
        f'<td style="text-align:right;color:{sh_col};font-weight:700;">{oos["sharpe"]:.2f}</td></tr>'
        f'<tr><td style="color:#94a3b8;">Sharpe 90% CI (bootstrap)</td>'
        f'<td style="text-align:right;color:{val_col};">{ci_s}</td>'
        f'<td style="color:#94a3b8;padding-left:18px;">OOS hit rate (active days)</td>'
        f'<td style="text-align:right;color:{val_col};">'
        f'{oos["hit"]*100:.0f}%</td></tr>'
        f'<tr><td style="color:#94a3b8;">OOS position changes</td>'
        f'<td style="text-align:right;color:{val_col};">{oos["trades"]}</td>'
        f'<td style="color:#94a3b8;padding-left:18px;">OOS max drawdown</td>'
        f'<td style="text-align:right;color:{val_col};">{oos["max_dd_pct"]:.1f}%</td></tr>'
        f'<tr><td style="color:#94a3b8;">Formation-window P&amp;L (in-sample, reference)</td>'
        f'<td style="text-align:right;color:#64748b;">{form["total_pct"]:+.1f}%</td>'
        f'<td style="color:#94a3b8;padding-left:18px;">Current trailing z</td>'
        f'<td style="text-align:right;color:{col};font-weight:700;">{z_now:+.2f}</td></tr>'
        '</table>'
        '<div style="color:#64748b;font-size:11px;margin-top:8px;">Methodology: pair selection, '
        'hedge β and the cointegration test use ONLY the formation window (first '
        f'{FORM_FRAC:.0%}); signals use a trailing z-score shifted one bar; positions '
        'execute the next bar. Caveats: no slippage/borrow costs; bootstrap CI assumes IID daily '
        'P&amp;L. A research signal, not investment advice.</div></div>')
    return signal_html, fig, stats_html


# ═════════════════════════════════════════════════════════════════════════════
#  Tab 6 — Price Scenarios (volatility cone)
# ═════════════════════════════════════════════════════════════════════════════

def tab_scenario(ticker_input):
    """Empirical volatility cone for a ticker's next 21 trading days."""
    t = (ticker_input or "").upper().strip()
    if not t:
        return ("<div style='color:#94a3b8;padding:12px;'>Enter a ticker.</div>", None)

    close = price_history(t, "2y")
    if close is None or len(close) < 130:
        return (f"<div style='color:#ef4444;padding:12px;'>Not enough price history for {t}.</div>", None)

    sigma = realized_daily_vol(close)
    if not np.isfinite(sigma):
        return (f"<div style='color:#ef4444;padding:12px;'>Could not estimate volatility for {t}.</div>", None)

    p0 = float(close.iloc[-1])
    H, K = HORIZON_DAYS, BAND_K
    cone = vol_cone(p0, sigma, H, K)
    term = cone["terminal"]
    hw = term["half_width_pct"]

    def card(lbl, price, ret, col):
        return (f'<div style="flex:1;background:{col}14;border:1px solid {col};border-radius:10px;'
                f'padding:12px 14px;text-align:center;">'
                f'<div style="color:{col};font-size:12px;font-weight:700;text-transform:uppercase;">{lbl}</div>'
                f'<div style="font-size:24px;font-weight:800;color:#e2e8f0;margin:4px 0;">${price:,.2f}</div>'
                f'<div style="color:{col};font-size:13px;">{ret:+.1%}</div></div>')
    cards = ('<div style="display:flex;gap:10px;margin:10px 0;">'
             + card(f"🟢 +{K:.1f}σ band", term["bull"], term["bull"] / p0 - 1, "#22c55e")
             + card("⬜ Base (zero drift)", term["base"], 0.0, "#9ca3af")
             + card(f"🔴 −{K:.1f}σ band", term["bear"], term["bear"] / p0 - 1, "#ef4444")
             + '</div>')

    # Honest disclosure of the return-model evaluation (why there's no point forecast)
    ev = model_evaluation_note()
    if ev is not None and not ev["usable"]:
        hr = f", directional hit rate {ev['hit_rate']*100:.0f}%" if ev.get("hit_rate") else ""
        model_note = (
            f'📉 <b>Why no point forecast?</b> A {ev["name"]} regression on technical + fundamental '
            f'features was evaluated for this horizon and scored <b>OOS R² = {ev["oos_r2"]:+.3f}</b>'
            f'{hr} — i.e. no out-of-sample predictive power. Publishing its point estimate as bull/bear '
            f'targets would be decorative. The defensible statement is the uncertainty band below.')
    elif ev is not None and ev["usable"]:
        model_note = (f'Model {ev["name"]} shows modest OOS R² = {ev["oos_r2"]:+.3f}; '
                      'the cone is still centered at zero drift as the conservative default.')
    else:
        model_note = ('No return model is shipped; near-term expected returns are indistinguishable '
                      'from zero at this horizon, so the cone is centered at zero drift.')

    header = (
        prov_badge("live") +
        '<div style="background:linear-gradient(135deg,#0c1d3a,#11162e);border:1px solid #1e3050;'
        'border-radius:12px;padding:16px 18px;margin-bottom:12px;">'
        '<div style="color:#64748b;font-size:12px;text-transform:uppercase;letter-spacing:.05em;">'
        f'Volatility Cone · {t} · {H}-trading-day horizon</div>'
        f'<div style="color:#94a3b8;font-size:13px;margin-top:6px;">current <b style="color:#e2e8f0;">'
        f'${p0:,.2f}</b> · realized daily σ <b style="color:#e2e8f0;">{sigma:.2%}</b> '
        f'(trailing {VOL_WINDOW}d) · {H}-day ±{K:.1f}σ band ≈ <b style="color:#e2e8f0;">'
        f'±{hw:.1%}</b> (lognormal, √t scaling)</div>'
        f'{cards}'
        '<div style="background:rgba(96,165,250,0.07);border-left:3px solid #60a5fa;border-radius:4px;'
        f'padding:8px 12px;margin-top:6px;color:#94a3b8;font-size:12px;line-height:1.5;">{model_note}'
        '</div>'
        '<div style="color:#64748b;font-size:11px;margin-top:6px;">'
        'The band is a statement about UNCERTAINTY, not a forecast: ±1.5σ covers ≈87% of 21-day '
        'outcomes if returns were normal (fat tails make real coverage somewhat lower). '
        'Not financial advice.</div></div>')

    fig = plot_vol_cone(close, cone, t, H, K)
    return header, fig


# ═════════════════════════════════════════════════════════════════════════════
#  App assembly
# ═════════════════════════════════════════════════════════════════════════════

CSS = """
.note-box {max-height: 440px; overflow-y: auto !important; background: #101a32;
           border: 1px solid #1e3050; border-radius: 10px; padding: 14px 18px;
           line-height: 1.6;}

* { box-sizing: border-box; }
body, .gradio-container {
    background: #080812 !important; color: #dde4f0 !important;
    font-family: 'Inter', 'Segoe UI', sans-serif !important;
}
.gradio-container { max-width: 1280px !important; margin: 0 auto !important; padding: 0 16px !important; }
.hero-banner {
    background: linear-gradient(135deg, #0d1b3e 0%, #12003e 40%, #001a3a 100%);
    border: 1px solid rgba(100,160,255,0.18);
    border-radius: 16px; padding: 28px 32px 22px;
    margin-bottom: 18px; position: relative; overflow: hidden;
}
.hero-banner::before {
    content: ''; position: absolute; inset: 0;
    background: radial-gradient(ellipse at 70% 50%, rgba(80,120,255,0.12) 0%, transparent 70%);
    pointer-events: none;
}
.hero-title {
    font-size: 2rem; font-weight: 800; letter-spacing: -0.5px;
    background: linear-gradient(90deg, #60a5fa, #a78bfa, #34d399);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    background-clip: text; margin: 0 0 6px;
}
.hero-sub { color: #8899bb; font-size: 0.88rem; margin: 0; }
.hero-pills { display: flex; gap: 8px; margin-top: 14px; flex-wrap: wrap; }
.pill {
    background: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.12);
    border-radius: 20px; padding: 3px 12px; font-size: 11px; color: #94a3b8;
}
.tab-nav { border-bottom: 1px solid #1e2a40 !important; background: transparent !important; }
.tab-nav button {
    background: transparent !important; color: #64748b !important;
    border: none !important; border-bottom: 2px solid transparent !important;
    padding: 10px 20px !important; font-weight: 500 !important;
    font-size: 13px !important; border-radius: 0 !important;
}
.tab-nav button:hover { color: #94a3b8 !important; }
.tab-nav button.selected {
    color: #60a5fa !important; border-bottom: 2px solid #60a5fa !important;
    background: rgba(96,165,250,0.06) !important;
}
input[type="text"], textarea {
    background: #0e1625 !important; border: 1px solid #1e3050 !important;
    border-radius: 8px !important; color: #e2e8f0 !important; font-size: 14px !important;
}
input[type="text"]:focus, textarea:focus {
    border-color: #60a5fa !important; box-shadow: 0 0 0 3px rgba(96,165,250,0.15) !important;
    outline: none !important;
}
button[variant="primary"] {
    background: linear-gradient(135deg, #3b82f6, #6366f1) !important;
    border: none !important; border-radius: 8px !important; color: #fff !important;
    font-weight: 600 !important; font-size: 13px !important;
    box-shadow: 0 4px 15px rgba(99,102,241,0.35) !important;
}
button[variant="primary"]:hover { transform: translateY(-1px) !important; box-shadow: 0 6px 20px rgba(99,102,241,0.50) !important; }
.gr-panel, .gr-box, .block { background: #0c1526 !important; border: 1px solid #1a2740 !important; border-radius: 12px !important; }
label { color: #64748b !important; font-size: 11px !important; text-transform: uppercase !important; letter-spacing: 0.5px !important; }
input[type="range"] { accent-color: #6366f1 !important; }
.gr-dataframe table { background: #0c1526 !important; border-radius: 8px !important; }
.gr-dataframe th { background: #111d30 !important; color: #60a5fa !important; font-size: 11px !important; text-transform: uppercase !important; border-bottom: 1px solid #1e3050 !important; }
.gr-dataframe td { color: #cbd5e1 !important; font-size: 13px !important; border-bottom: 1px solid #0e1a2a !important; }
.gr-dataframe tr:hover td { background: #111d30 !important; }
.gr-plot { background: #0c1526 !important; border-radius: 12px !important; border: 1px solid #1a2740 !important; }
::-webkit-scrollbar { width: 6px; } ::-webkit-scrollbar-track { background: #0c1526; }
::-webkit-scrollbar-thumb { background: #1e3050; border-radius: 3px; }
"""

HERO_HTML = """
<div class="hero-banner">
  <p class="hero-title">⚡ AI-Powered Equity Research Platform</p>
  <p class="hero-sub">Live quantitative analysis for any public ticker —
     transparent scorecard · out-of-sample pairs stat-arb · volatility cones ·
     FinBERT document research · AI analyst notes</p>
  <div class="hero-pills">
    <span class="pill">📡 Live via yfinance</span>
    <span class="pill">🧠 Mistral-7B Generation</span>
    <span class="pill">🔍 BGE-small + FAISS Retrieval</span>
    <span class="pill">🏦 FinBERT Sentiment</span>
    <span class="pill">🌍 200-Ticker Universe</span>
    <span class="pill">✅ Look-ahead-free backtests</span>
    <span class="pill">Uri Sivan · Reichman University</span>
  </div>
</div>
"""


def build_app() -> gr.Blocks:
    theme = gr.themes.Base(
        primary_hue=gr.themes.colors.blue,
        secondary_hue=gr.themes.colors.indigo,
        neutral_hue=gr.themes.colors.slate,
        font=[gr.themes.GoogleFont("Inter"), "ui-sans-serif", "system-ui"],
    ).set(
        body_background_fill="#080812",
        body_text_color="#dde4f0",
        block_background_fill="#0c1526",
        block_border_color="#1a2740",
        block_label_text_color="#64748b",
        input_background_fill="#0e1625",
        input_border_color="#1e3050",
        button_primary_background_fill="linear-gradient(135deg, #3b82f6, #6366f1)",
        button_primary_text_color="#ffffff",
    )

    with gr.Blocks(css=CSS, theme=theme) as demo:
        gr.HTML(HERO_HTML)

        # ── Tab 1: Analyze Any Stock ──────────────────────────────────────────
        with gr.Tab("📊 Analyze Any Stock"):
            gr.HTML("""
<div style="background:linear-gradient(90deg,rgba(59,130,246,0.08),transparent);
     border-left:3px solid #3b82f6;border-radius:4px;padding:10px 14px;margin-bottom:12px;
     color:#94a3b8;font-size:13px;">
  Enter any ticker — S&P 500, Nasdaq, or global — for a live quant deep-dive: a
  <b>transparent heuristic scorecard</b> (technical + fundamental + market signal, all rules
  documented in code — not a black-box prediction), an AI analyst note, and two peer engines.
</div>""")
            with gr.Row(equal_height=True):
                t1_ticker = gr.Textbox(label="Ticker Symbol",
                                       placeholder="AAPL · TSLA · NVDA · IONQ · XOM …", scale=4)
                t1_topk = gr.Slider(3, 10, value=5, step=1, label="Peer Count", scale=1)
                t1_btn = gr.Button("⚡ Analyze", variant="primary", scale=1)

            t1_score   = gr.HTML()
            t1_metrics = gr.HTML()
            with gr.Row(equal_height=False):
                with gr.Column(scale=3):
                    t1_price_plot = gr.Plot(label="Price History + Bollinger Bands", show_label=True)
                with gr.Column(scale=2):
                    t1_gauge_plot = gr.Plot(label="Scorecard", show_label=True)
            t1_note = gr.Markdown(elem_classes=["note-box"],
                                  value="_The AI analyst note appears here after you analyze a ticker._")
            gr.HTML("""
<div style="margin-top:8px;color:#64748b;font-size:12px;line-height:1.5;">
  🔗 <b style="color:#93c5fd;">Peer engine</b> — each stock is a unit vector of 11
  <b>standardized live features</b> (RSI · MACD · BB%B · momentum · margins · ROE · growth ·
  valuation · market signal · volume); peers are retrieved by <b>cosine similarity</b> against the
  live bellwether  The narrative peers below use <b>FAISS</b> over the winning text embeddings (BGE-small, per winner.json).
</div>""")
            t1_peers = gr.Dataframe(
                label="🔗 Closest Peers — cosine similarity (standardized live features)",
                interactive=False, wrap=True)
            t1_text_peers = gr.HTML()

            t1_io = dict(fn=tab_analyze, inputs=[t1_ticker, t1_topk],
                         outputs=[t1_score, t1_metrics, t1_note, t1_price_plot,
                                  t1_gauge_plot, t1_peers, t1_text_peers])
            t1_btn.click(**t1_io)
            t1_ticker.submit(**t1_io)
            gr.Examples(examples=[["AAPL", 5], ["NVDA", 5], ["IONQ", 5]],
                        inputs=[t1_ticker, t1_topk], outputs=t1_io["outputs"],
                        fn=tab_analyze, run_on_click=True, cache_examples=False,
                        label="Quick start — one click runs the full analysis")

        # ── Tab 2: Universe & Factor Screener ─────────────────────────────────
        with gr.Tab("🌍 Universe & Factor Screener"):
            gr.HTML(f"""
<div style="background:linear-gradient(90deg,rgba(251,191,36,0.08),transparent);
     border-left:3px solid #fbbf24;border-radius:4px;padding:10px 14px;margin-bottom:12px;
     color:#94a3b8;font-size:13px;">
  Ranks the <b>full 200-ticker universe</b> by a <b style="color:#fde68a;">Value · Quality · Momentum</b>
  factor model (winsorized, <b>sector-neutral</b> cross-sectional z-scores — so "cheap" means cheap
  <i>vs its own sector</i>, not a hidden sector bet). Drag the weights to re-rank instantly.
  {prov_badge("synth")}
  <span style="color:#f59e0b;font-size:12px;">Factor inputs are the project's synthetic fundamentals;
  the deep-dive below pulls real live data.</span>
</div>""")
            with gr.Row():
                fs_value = gr.Slider(0, 3, value=1, step=0.1, label="💰 Value weight")
                fs_qual  = gr.Slider(0, 3, value=1, step=0.1, label="⭐ Quality weight")
                fs_mom   = gr.Slider(0, 3, value=1, step=0.1, label="🚀 Momentum weight")
            fs_sectors = gr.CheckboxGroup(choices=sectors(),
                                          value=sectors(), label="Filter by Sector")
            with gr.Row(equal_height=True):
                fs_neutral = gr.Checkbox(value=True, label="Sector-neutral z-scores", scale=2)
                fs_topn = gr.Slider(10, 200, value=25, step=5, label="Show top N", scale=2)
                fs_btn = gr.Button("🏆 Re-rank", variant="primary", scale=1)

            fs_table = gr.Dataframe(
                label="Factor Leaderboard — 🟢/🟡/🔴 attractiveness percentile within your filter, then the three factor tilts (+ above sector/universe average, − below)",
                interactive=False, wrap=True)

            with gr.Accordion("🔬 Deep-dive the #1-ranked pick into a live dossier", open=False):
                fs_dd_btn = gr.Button("Pull live dossier on the top pick", variant="primary")
                fs_report = gr.HTML()
                fs_price  = gr.Plot(label="1-Year Price + Bollinger Bands")
                fs_news   = gr.HTML()

            fs_inputs = [fs_value, fs_qual, fs_mom, fs_sectors, fs_neutral, fs_topn]
            fs_out = [fs_table]
            fs_btn.click(fn=tab_universe_screen, inputs=fs_inputs, outputs=fs_out)
            for comp in (fs_value, fs_qual, fs_mom, fs_topn):
                comp.release(fn=tab_universe_screen, inputs=fs_inputs, outputs=fs_out)
            fs_neutral.change(fn=tab_universe_screen, inputs=fs_inputs, outputs=fs_out)
            fs_sectors.change(fn=tab_universe_screen, inputs=fs_inputs, outputs=fs_out)
            fs_dd_btn.click(fn=tab_universe_deepdive, inputs=fs_inputs,
                            outputs=[fs_report, fs_price, fs_news])
            # Populate the leaderboard on page load so the tab is never blank.
            demo.load(fn=tab_universe_screen, inputs=fs_inputs, outputs=fs_out)

        # ── Tab 3: Analyst Terminal ───────────────────────────────────────────
        with gr.Tab("📑 Analyst Terminal"):
            gr.HTML("""
<div style="background:linear-gradient(90deg,rgba(251,113,133,0.08),transparent);
     border-left:3px solid #fb7185;border-radius:4px;padding:10px 14px;margin-bottom:12px;
     color:#94a3b8;font-size:13px;">
  The full <b style="color:#fda4af;">single-screen research dossier</b> on any ticker —
  valuation multiples, margin stack, financial health, growth, dividends,
  <b>analyst price targets &amp; consensus</b>, ownership &amp; short interest,
  risk levels, trailing returns, company profile, and live news. Layered data sources
  (history → fast_info → .info → Finnhub) keep the cards populated even when Yahoo rate-limits.
</div>""")
            with gr.Row(equal_height=True):
                t4_ticker = gr.Textbox(label="Ticker Symbol",
                                       placeholder="AAPL · MSFT · JPM · XOM · JNJ …", scale=4)
                t4_btn = gr.Button("📑 Pull Full Dossier", variant="primary", scale=1)
            t4_report = gr.HTML()
            t4_price  = gr.Plot(label="1-Year Price + Bollinger Bands")
            t4_news   = gr.HTML()
            t4_btn.click(fn=tab_dossier, inputs=[t4_ticker], outputs=[t4_report, t4_price, t4_news])
            t4_ticker.submit(fn=tab_dossier, inputs=[t4_ticker], outputs=[t4_report, t4_price, t4_news])
            gr.Examples(examples=[["AAPL"], ["JPM"], ["XOM"]],
                        inputs=[t4_ticker], outputs=[t4_report, t4_price, t4_news],
                        fn=tab_dossier, run_on_click=True, cache_examples=False,
                        label="Quick start — one click pulls the dossier")

        # ── Tab 4: Document Research ──────────────────────────────────────────
        with gr.Tab("🧠 Document Research"):
            gr.HTML("""
<div style="background:linear-gradient(90deg,rgba(34,197,94,0.08),transparent);
     border-left:3px solid #22c55e;border-radius:4px;padding:10px 14px;margin-bottom:12px;
     color:#94a3b8;font-size:13px;">
  Paste or <b style="color:#86efac;">upload a document</b> (.txt / .pdf) — a research note, news
  article, earnings-call excerpt, or filing. Two models score it side by side:
  <b style="color:#93c5fd;">our in-domain model</b> (trained on this project's corpus — provenance
  disclosed inline) and <b>FinBERT</b>, with an agreement read. Plus the exact sentences driving
  the call and an AI research brief.
</div>""")
            ds_in = gr.Textbox(label="Research / news / earnings text",
                               placeholder="Paste a paragraph or a full note here…", lines=10)
            ds_file = gr.File(label="…or upload a document (.txt, .pdf)", file_types=[".txt", ".pdf"])
            ds_btn = gr.Button("🧠 Analyze Document", variant="primary")
            ds_head   = gr.HTML()
            ds_detail = gr.HTML()
            gr.HTML('<div style="color:#64748b;font-size:12px;text-transform:uppercase;'
                    'letter-spacing:.05em;margin-top:14px;">AI research brief</div>')
            ds_report = gr.Markdown()
            ds_btn.click(fn=tab_document, inputs=[ds_in, ds_file],
                         outputs=[ds_head, ds_detail, ds_report])
            ds_in.submit(fn=tab_document, inputs=[ds_in, ds_file],
                         outputs=[ds_head, ds_detail, ds_report])
            gr.Examples(
                examples=[
                    ["NVIDIA crushed estimates with data-center revenue up 154% year over year. "
                     "Management raised full-year guidance well above consensus and announced a new "
                     "$25B buyback. Demand for its AI accelerators continues to outstrip supply."],
                    ["Boeing slipped after another production halt and a fresh regulatory probe into "
                     "quality lapses. Deliveries missed for the third straight quarter and free cash "
                     "flow turned sharply negative. Management withdrew its annual guidance."],
                    ["The company reported results broadly in line with expectations. Revenue was flat "
                     "year over year and management reaffirmed prior guidance, citing a stable but "
                     "uncertain demand environment heading into next quarter."],
                ],
                inputs=[ds_in], outputs=[ds_head, ds_detail, ds_report],
                fn=lambda t: tab_document(t, None), run_on_click=True, cache_examples=False,
                label="One click analyzes a bullish / bearish / neutral example")

        # ── Tab 5: Pairs Trading ──────────────────────────────────────────────
        with gr.Tab("📈 Pairs Trading"):
            gr.HTML("""
<div style="background:linear-gradient(90deg,rgba(56,189,248,0.08),transparent);
     border-left:3px solid #38bdf8;border-radius:4px;padding:10px 14px;margin-bottom:12px;
     color:#94a3b8;font-size:13px;">
  <b style="color:#7dd3fc;">Statistical arbitrage without look-ahead.</b> Pair selection, the
  Engle–Granger cointegration test and the hedge ratio are estimated on a
  <b>formation window</b> only; the reported backtest trades the subsequent
  <b>out-of-sample window</b> with a trailing (causal) z-score and next-bar execution,
  net of costs, with a bootstrap confidence interval on the Sharpe. Pairs that fail the
  cointegration screen are flagged NO&nbsp;TRADE rather than presented as valid.
</div>""")
            with gr.Row(equal_height=True):
                pt_a = gr.Textbox(label="Ticker", placeholder="e.g. KO, GS, XOM, AAPL …", scale=2)
                pt_b = gr.Textbox(label="Hedge leg (optional — auto-picked if blank)",
                                  placeholder="auto: best cointegrated peer", scale=2)
                pt_btn = gr.Button("📈 Run Stat-Arb", variant="primary", scale=1)
            with gr.Row():
                pt_look  = gr.Slider(250, 504, value=504, step=21,
                                     label="History window (trading days; 60% formation / 40% OOS)")
                pt_entry = gr.Slider(1.0, 3.0, value=2.0, step=0.1, label="Entry threshold (σ)")
            pt_signal = gr.HTML()
            pt_chart  = gr.Plot(label="Trailing z-score & cumulative P&L (formation shaded)")
            pt_stats  = gr.HTML()
            pt_btn.click(fn=tab_pairs, inputs=[pt_a, pt_b, pt_look, pt_entry],
                         outputs=[pt_signal, pt_chart, pt_stats])
            pt_a.submit(fn=tab_pairs, inputs=[pt_a, pt_b, pt_look, pt_entry],
                        outputs=[pt_signal, pt_chart, pt_stats])
            gr.Examples(examples=[["KO", "PEP"], ["GS", "MS"], ["XOM", "CVX"]],
                        inputs=[pt_a, pt_b], outputs=[pt_signal, pt_chart, pt_stats],
                        fn=lambda a, b: tab_pairs(a, b), run_on_click=True, cache_examples=False,
                        label="Classic pairs — one click runs the backtest")

        # ── Tab 6: Price Scenarios ────────────────────────────────────────────
        with gr.Tab("🔮 Price Scenarios"):
            gr.HTML("""
<div style="background:linear-gradient(90deg,rgba(96,165,250,0.10),transparent);
     border-left:3px solid #60a5fa;border-radius:4px;padding:10px 14px;margin-bottom:12px;
     color:#94a3b8;font-size:13px;">
  A <b style="color:#93c5fd;">21-day empirical volatility cone</b>: the ticker's own realized
  volatility, scaled by √t under a lognormal model. We evaluated a return-prediction model for
  this horizon and it scored <b>negative out-of-sample R²</b> — so this tab deliberately shows
  <b>measured uncertainty instead of a point forecast</b>. That negative result is disclosed on
  the card: knowing what <i>doesn't</i> predict is part of the analysis.
</div>""")
            with gr.Row(equal_height=True):
                ps_t   = gr.Textbox(label="Ticker", placeholder="e.g. NVDA, AAPL, XOM …", scale=3)
                ps_btn = gr.Button("🔮 Project Cone", variant="primary", scale=1)
            ps_signal = gr.HTML()
            ps_chart  = gr.Plot(label="126d actual + 21d √t volatility cone")
            ps_btn.click(fn=tab_scenario, inputs=[ps_t], outputs=[ps_signal, ps_chart])
            ps_t.submit(fn=tab_scenario, inputs=[ps_t], outputs=[ps_signal, ps_chart])
            gr.Examples(examples=[["NVDA"], ["AAPL"], ["TSLA"]],
                        inputs=[ps_t], outputs=[ps_signal, ps_chart],
                        fn=tab_scenario, run_on_click=True, cache_examples=False,
                        label="One click projects the cone")

        # Footer
        gr.HTML("""
<div style="text-align:center;margin-top:20px;padding:14px;
     border-top:1px solid #1a2740;font-size:11px;color:#334155;">
  Data: yfinance (live) &nbsp;·&nbsp; Dataset: Uris001/equity-research-dataset (synthetic corpus)
  &nbsp;·&nbsp; Models: Mistral-7B · FinBERT · BGE-small &nbsp;·&nbsp;
  Backtests: out-of-sample, look-ahead-free &nbsp;·&nbsp;
  <span style="color:#e74c3c;">Not financial advice.</span>
</div>""")

    return demo


# ═════════════════════════════════════════════════════════════════════════════
#  Entry point (from app.py)
# ═════════════════════════════════════════════════════════════════════════════
import threading as _threading


def load_artifacts():
    """Load all heavy artifacts once at startup."""
    load()               # HF dataset + factor table (instant screener)
    init_text_index()    # FAISS text index + sentence encoder
    init_client()        # HF Inference client (no-op without HF_TOKEN)
    # The live peer index needs ~40 yfinance fetches — build it in the
    # background so the first Analyze click doesn't absorb the cost.
    _threading.Thread(target=build_live_index, daemon=True).start()
    print("[startup] All artifacts loaded.")


if __name__ == "__main__":
    load_artifacts()
    app = build_app()
    app.launch(server_name="0.0.0.0", server_port=7860, share=False)
