---
title: Ishi Labo 石LABO
emoji: 🪨
colorFrom: gray
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
short_description: Stone restoration, architecture & landscape — Fukuoka, Japan
---

# Ishi Labo 石LABO

Bilingual (JA / EN) site for **Ishi Labo (石LABO)**, Fukutsu, Fukuoka — **stone-trouble
technical consulting and material supply for building management companies**, on top of the
original restoration / architecture / landscape practice.

The proposition: management companies rarely have anyone who can identify a stone problem, so
every occurrence goes out to a general contractor or specialist at specialist prices. Ishi Labo
supplies the judgement — diagnosis, method statement, on-site instruction — while the work is
carried out by the cleaning contractor the client already employs, using materials Ishi Labo
supplies. Sold as an annual consulting contract.

**Live:** https://aisnsio-ishilab.hf.space/

## Stack

Zero-dependency **Node 22** HTTP server (`server.js`) serving `public/` on port 7860.
No build step, no database, no npm install.

## Routes

| Route | Purpose |
| --- | --- |
| `/` | The site (single self-contained `public/index.html`) |
| `/healthz` | Liveness + uptime JSON |
| `POST /api/quote` | Stores an enquiry — trouble, stone, place, area, plan interest, photos |
| `GET /api/quote/recent?token=…` | Reads stored enquiries (needs `CONTACT_TOKEN`) |
| `GET /api/quote/photo/<file>?token=…` | Serves an attached photo (needs `CONTACT_TOKEN`) |

## Editing the trouble catalogue

The 13 diagnosis cases and the consulting/plan sections are **generated** — do not hand-edit
them inside `public/index.html`. Edit the data, then rebuild:

```
tools/troubles.a.json   # cases 1–7   (bilingual: symptom, cause, method, materials, mistakes)
tools/troubles.b.json   # cases 8–13
tools/build_sections.py # flow steps, plan tiers and the comparison table live here

python3 tools/build_sections.py     # rewrites the marked blocks in public/index.html
```

The builder also keeps the enquiry form's trouble picker in sync with the catalogue.
Plan pricing is deliberately left as “料金はお問い合わせください” — set real figures in the
`PLANS` table in `tools/build_sections.py` when they are decided.

## Space configuration

| Name | Kind | Purpose |
| --- | --- | --- |
| `CONTACT_TOKEN` | secret | Required to read `/api/quote/recent`; without it that route always returns 401 |
| `DATA_DIR` | variable | Where `quotes.ndjson` is written (defaults to `/home/node/data`) |

> Quote requests are written to `DATA_DIR/quotes.ndjson` on the container's
> local disk, so they are cleared when the Space rebuilds or sleeps. Check
> `/api/quote/recent` (or the Space run log — every submission is logged) before
> a rebuild, or wire the endpoint to an HTTPS mail API for permanent delivery.
> Hugging Face Spaces block outbound SMTP, so plain mail sending will not work here.

## Photographs

Imagery is **self-hosted** in `public/img/` — no external image host, which is why
`img-src` in the CSP is `'self' data:`. The current photographs are colour stock from
Pexels (free for commercial use, no attribution required), chosen to match the look of
Japanese exterior/stone-work sites: bright natural light, real stone, saturated colour.

They are still **illustrative**. To use real project photographs, drop the files into
`public/img/` and point the `src` at them — the file names say what each slot is for:

| File | Slot |
| --- | --- |
| `hero-courtyard.jpg` | Hero background |
| `about-cleaning.jpg` | About section portrait |
| `ba-before.jpg` / `ba-after.jpg` | Before/after slider |
| `work-*.jpg` | Portfolio tiles |
| `tex-*.jpg` | Spare stone textures |

Keep them around 900–1600px wide and under ~400 KB. The before/after slider carries a
visible "illustrative photographs" note — remove it once the real pair is in.

Brand assets live in `public/brand-assets/`. The site logo and favicon are
embedded in the HTML as data URIs, so the page renders standalone.
