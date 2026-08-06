---
title: Color Palette Recommender
emoji: 🎨
colorFrom: blue
colorTo: pink
sdk: gradio
sdk_version: 4.44.1
python_version: "3.11"
app_file: app.py
pinned: false
license: mit
---

# Sistem Rekomendasi Palet Warna

GUI demo skripsi sarjana — sistem rekomendasi palet warna berbasis DistilBERT + CVAE.

## Pipeline

```
Teks (ID/EN) => Translator (jika ID) => DistilBERT (768-dim embedding)
             => CVAE (warna utama RGB) => Teori Harmoni Itten (4 warna pendukung)
             => Palet 5 warna
```

## Konfigurasi (HF Space Secrets)

Set environment variable:
- `HF_MODEL_REPO` — repo HF Hub berisi model weights
  (default: `lingrdnz/color-palette-recommender`)
