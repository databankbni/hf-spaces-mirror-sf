---
title: FinAI Wardrobe API
emoji: 👕
colorFrom: blue
colorTo: purple
sdk: docker
app_port: 7860
pinned: false
---

# FinAI Wardrobe API (Backend Phase 1)

Mobile wardrobe backend for testing before iOS/Android apps.

- Open `/docs` for interactive API
- `GET /health` — service status
- `POST /api/v1/recommendations` — AI style suggestions

Set Space secrets:
- `HF_TOKEN` — Hugging Face Inference API token
- `HF_INFERENCE_MODEL` — e.g. `sentence-transformers/all-MiniLM-L6-v2`
