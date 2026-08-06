---
title: Local Business Intelligence API
emoji: 🧭
colorFrom: blue
colorTo: green
sdk: docker
app_port: 7860
pinned: false
license: mit
short_description: Business website lead intelligence API.
---

# Local Business Intelligence API

FastAPI backend for RapidAPI listing. It enriches public business websites with contacts, social links, SEO/conversion signals, opportunity score, confidence score and next best outreach action.

## Endpoints

- `GET /health`
- `GET /openapi.json`
- `POST /enrich`

## Example

```bash
curl -X POST "$SPACE_URL/enrich"       -H 'content-type: application/json'       -d '{"url":"https://www.sorbillo.it","businessName":"Gino Sorbillo","category":"restaurant","location":"Naples, Italy"}'
```

## Compliance

Fetches only public pages supplied by the user. No logins, no private dashboards, no paywall bypass.
