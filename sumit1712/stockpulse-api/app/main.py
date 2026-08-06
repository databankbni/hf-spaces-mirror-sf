"""StockPulse API — NSE/BSE prediction dashboard backend.

Run locally:  uvicorn app.main:app --reload --port 8000
Docker/HF:    Dockerfile included (listens on $PORT, default 7860)

Env vars:
    ALLOWED_ORIGINS  comma-separated frontend origins for CORS (default "*").
                     e.g. "https://stockpulse.vercel.app"
    PORT             port to bind (set by the host; Dockerfile defaults to 7860)
"""
import os
import time

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from .data import fetch_history, fetch_quote_meta, search_symbols, yahoo_symbol
from .model import predict
from .signals import compute_signal

app = FastAPI(title="StockPulse API", version="1.0.0")

_origins_env = os.getenv("ALLOWED_ORIGINS", "*").strip()
_allowed_origins = ["*"] if _origins_env == "*" else [
    o.strip() for o in _origins_env.split(",") if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,  # set ALLOWED_ORIGINS to your Vercel domain
    allow_methods=["*"],
    allow_headers=["*"],
)

# prediction cache: symbol -> (ts, payload). Model training is ~2-4s per stock.
_PRED_CACHE: dict[str, tuple[float, dict]] = {}
PRED_TTL = 60 * 15


@app.get("/api/health")
def health():
    return {"status": "ok", "ts": time.time()}


@app.get("/api/search")
def search(q: str = Query(..., min_length=1)):
    """Autocomplete NSE/BSE symbols by name or ticker."""
    try:
        return {"results": search_symbols(q)}
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Search failed: {e}")


@app.get("/api/validate")
def validate(symbol: str = Query(...), exchange: str = Query("NSE")):
    """Check a symbol exists before adding it to the watchlist."""
    try:
        df = fetch_history(symbol, exchange)
        return {
            "valid": True,
            "yahoo_symbol": yahoo_symbol(symbol, exchange),
            "last_close": round(float(df["Close"].iloc[-1]), 2),
            "rows": len(df),
        }
    except Exception as e:
        return {"valid": False, "error": str(e)}


@app.get("/api/predict")
def predict_endpoint(symbol: str = Query(...), exchange: str = Query("NSE")):
    key = yahoo_symbol(symbol, exchange)
    now = time.time()
    if key in _PRED_CACHE and now - _PRED_CACHE[key][0] < PRED_TTL:
        return _PRED_CACHE[key][1]

    try:
        df = fetch_history(symbol, exchange)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Data fetch failed: {e}")

    try:
        prediction = predict(df)
        signal = compute_signal(df)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Model error: {e}")

    meta = fetch_quote_meta(symbol, exchange)
    closes = df["Close"].tail(60)
    prev_close = float(df["Close"].iloc[-2])
    last_close = float(df["Close"].iloc[-1])

    payload = {
        "symbol": symbol.upper().replace(".NS", "").replace(".BO", ""),
        "exchange": exchange.upper(),
        "yahoo_symbol": key,
        "meta": meta,
        "quote": {
            "last_close": round(last_close, 2),
            "change_pct": round((last_close / prev_close - 1) * 100, 2),
            "as_of": str(df.index[-1].date()),
        },
        "sparkline": [round(float(v), 2) for v in closes.values],
        "sparkline_dates": [str(d.date()) for d in closes.index],
        "prediction": prediction,
        "signal": signal,
        "disclaimer": (
            "Model outputs are probabilistic estimates from historical patterns, "
            "shown with out-of-sample backtest accuracy. Not investment advice."
        ),
    }
    _PRED_CACHE[key] = (now, payload)
    return payload
