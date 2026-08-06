FROM python:3.10-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
ENV CATALOG_PATH=/app/app/data/catalog.json
ENV AVATARS_PATH=/app/app/data/avatars.json
ENV DATABASE_PATH=/data/wardrobe.db
ENV TRYON_PREVIEW_ONLY=true
ENV CORS_ORIGINS=*

EXPOSE 7860
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "7860"]
