FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1         PYTHONUNBUFFERED=1         PYTHONPATH=/app/src         PORT=7860

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY src ./src
COPY README.md ./README.md

EXPOSE 7860
CMD ["sh", "-c", "uvicorn localbiz_intel.api:app --host 0.0.0.0 --port ${PORT:-7860}"]
