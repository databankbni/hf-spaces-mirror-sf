---
language: en
license: apache-2.0
tags:
  - fashion
  - recommendation-system
  - mobile
  - feature-extraction
datasets:
  - synthetic
---

# FinAI Style Matcher (companion model)

**Purpose:** Rank catalog items for outfit compatibility using text/style context.

**Phase 1 (current):** Uses public `sentence-transformers/all-MiniLM-L6-v2` via HF Inference API with original heuristic fallback in the Wardrobe API.

**Phase 2 (planned):** Fine-tune on synthetic outfit compatibility pairs generated in-house.

## Inference example

```python
import os
import requests

API_URL = "https://api-inference.huggingface.co/models/sentence-transformers/all-MiniLM-L6-v2"
headers = {"Authorization": f"Bearer {os.environ['HF_TOKEN']}"}

payload = {"inputs": ["casual minimal streetwear", "Aero Tee", "Classic Denim"]}
response = requests.post(API_URL, headers=headers, json=payload)
print(response.json())
```

## Licensing

- Wrapper code: Apache 2.0 (this repo)
- Base model: Apache 2.0 (sentence-transformers)
- Training data (future): FinAI synthetic only — no scraped catalogs

## Versioning

| Version | Notes |
|---------|--------|
| v0.1 | Heuristic + optional HF embeddings |
| v1.0 | Fine-tuned FinAI style-matcher (planned) |
