---
title: ARYVV Health Bot
emoji: 💬
colorFrom: green
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
license: mit
---

# ARYVV Health Bot API

FastAPI backend for the **ARYVV Wellness Coach** chat widget.

- **OpenAI GPT-5.4 mini**
- Physician-supervised program catalog + symptom routing
- ChromaDB RAG over conversation playbooks
- PHI anonymization (Presidio)
- Firebase order lookup

## Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/health` | Health check |
| GET | `/api/onboarding` | Greeting + priority buttons |
| POST | `/api/chat` | Chat (message + history) |
| POST | `/api/chat/stream` | Streaming chat |
| GET | `/docs` | OpenAPI docs |

## Space secrets (Settings → Repository secrets)

Set these in the Hugging Face Space — **do not commit** `.env`:

| Variable | Required | Example |
|----------|----------|---------|
| `OPENAI_API_KEY` | Yes | `sk-...` |
| `CORS_ORIGINS` | Yes | `https://aryvv-staging.web.app,https://YOUR-SPACE.hf.space` |
| `BASE_URL` | No | `https://aryvv-staging.web.app` |
| `OPENAI_MODEL` | No | `gpt-5.4-mini` |
| `PHI_ANONYMIZATION_ENABLED` | No | `true` |
| `PHI_WARMUP_ON_START` | No | `true` |
| `FIREBASE_ENABLED` | No | `true` |
| `FIREBASE_PROJECT_ID` | No | `lyvvn-7f065` |
| `FIREBASE_ORDERS_COLLECTION` | No | `orders` |
| `FIREBASE_SERVICE_ACCOUNT_JSON` | For order lookup | minified JSON one line |
| `FIREBASE_API_KEY` | Alt auth | from Firebase web config |
| `FIREBASE_EMAIL` | Alt auth | Firebase user email |
| `FIREBASE_PASSWORD` | Alt auth | Firebase user password |
| `FIREBASE_REFRESH_TOKEN` | Alt auth | Firebase refresh token |

## Widget embed

Point your chat widget at this Space (HTTPS):

```html
<script
  src="https://your-cdn.example/chat-widget.js"
  defer
  data-api-url="https://YOUR-USERNAME-aryvv-health-bot.hf.space/api/chat"
></script>
```

## Verify

```bash
curl https://YOUR-SPACE.hf.space/api/health
```
