---
title: Fin Analytiker
emoji: 📊
colorFrom: blue
colorTo: green
sdk: docker
app_file: app.py
pinned: false
---

# Financial Analysis API

This API provides financial analysis for businesses using AI.

## API Endpoints

### Check Documents
GET /api/check-documents?type=profitability

### Start Analysis
POST /api/start-analysis
Body: {"type": "profitability"}

### Generate Observations
POST /api/generate-observation
Body: {"ratios": {"gross_margin": 45.2}}

## Environment Variables
- GROQ_API_KEY
- SUPABASE_URL  
- SUPABASE_ANON_KEY

These are set as repository secrets in this Space.