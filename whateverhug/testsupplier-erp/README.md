---
title: TestSupplier Source ERP
emoji: 🏭
colorFrom: indigo
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
---

# TestSupplier-Advanced-Materials — Source ERP Console

Dummy supplier source system for downstream extraction/AI-remap testing.
Three surfaces: scrapable HTML, REST API under `/api/v1/` (Swagger at `/docs`),
and stable file URLs under `/files/`. Data Generator with schema-drift toggle,
change feed, webhooks, and a Restart Sandbox reset.

> When creating the Hugging Face Space, rename this file to `README.md` in the
> Space repo — the YAML header above tells Spaces to run the Dockerfile on port 7860.
