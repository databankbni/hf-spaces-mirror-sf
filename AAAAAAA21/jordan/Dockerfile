# ARYVV Health Bot — Hugging Face Docker Space
#
# Intended layout: backend files live at the Space repository root
# (main.py, app/, data/, scripts/, requirements.txt next to this file).
#
# Local test from repo root (copy backend/* into a temp folder with this file):
#   docker build -t aryvv-health-bot .
#   docker run -p 7860:7860 -e OPENAI_API_KEY=... -e PORT=7860 aryvv-health-bot

FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=7860

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Catalog JSON + Chroma index (chroma/ is gitignored locally; build it in the image)
RUN python scripts/sync_catalog.py && python scripts/build_vector_index.py

EXPOSE 7860

CMD uvicorn main:app --host 0.0.0.0 --port ${PORT}
