#!/bin/sh
# Container entrypoint. Reseeds if the baseline restore-point is missing
# (e.g. a fresh volume), then serves on $PORT (host-injected; 7860 on HF Spaces).
if [ ! -d data/baseline_files ]; then
    echo "Baseline missing - seeding..."
    python seed.py
fi
exec uvicorn app:app --host 0.0.0.0 --port "${PORT:-8000}" \
     --proxy-headers --forwarded-allow-ips="*"
