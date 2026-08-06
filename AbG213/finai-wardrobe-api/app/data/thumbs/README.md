# Clothing thumbnail images (local dev)

Drop **your own** original product photos here (WebP or PNG recommended).

## Example (images already in repo)

From project root:

```bash
python3 scripts/prepare_catalog_thumbs.py
```

This writes **clean flat-lay** thumbnails (no on-model photos). On-model product shots cause overlay "hallucinations" in 2D try-on.

Or copy a single item manually:

```bash
cp /path/to/your/shirt.jpg services/wardrobe-api/app/data/thumbs/top_001.jpg
```

```
top_001.webp      → Aero Tee
top_002.webp      → Nimbus Hoodie
bottom_001.webp   → Classic Denim
shoes_001.webp    → Pulse Sneaker
...
```

## URL in catalog.json

For local testing, set:

```json
"thumbnail_url": "http://127.0.0.1:8055/static/thumbs/top_001.webp"
```

Restart API after adding files: `./scripts/run_local.sh`

## Upload via API (alternative)

```bash
curl -X POST "http://127.0.0.1:8055/api/v1/upload-custom-item?category=top&name=My%20Tee" \
  -H "X-User-Id: demo" \
  -F "file=@/path/to/shirt.webp"
```

Production: images go to CDN after `generate-3d` pipeline.
