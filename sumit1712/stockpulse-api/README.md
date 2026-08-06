---
title: StockPulse API
emoji: 📈
colorFrom: yellow
colorTo: red
sdk: docker
app_port: 7860
pinned: false
---

# StockPulse API

FastAPI backend for the StockPulse NSE/BSE prediction dashboard. Fetches
Yahoo Finance history, trains a per-stock XGBoost model, and returns a
forecast with an out-of-sample backtest scorecard.

## Endpoints
- `GET /api/health` — liveness check
- `GET /api/search?q=` — NSE/BSE symbol autocomplete
- `GET /api/validate?symbol=&exchange=` — check a symbol has enough history
- `GET /api/predict?symbol=&exchange=` — full prediction payload

## Config (env vars)
| Var | Default | Purpose |
|-----|---------|---------|
| `ALLOWED_ORIGINS` | `*` | Comma-separated frontend origins for CORS. Set to your Vercel URL in production. |
| `PORT` | `7860` | Bind port (set automatically by the host). |

## Run locally
```bash
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
