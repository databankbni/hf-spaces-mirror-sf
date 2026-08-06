FROM python:3.12-slim

WORKDIR /app

# System libs some wheels (xgboost/scikit-learn) expect at runtime.
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# Hugging Face Spaces expects the app on 7860; Render/Railway inject $PORT.
ENV PORT=7860
EXPOSE 7860

# Shell form so ${PORT} is expanded by the host at runtime.
CMD uvicorn app.main:app --host 0.0.0.0 --port ${PORT}
