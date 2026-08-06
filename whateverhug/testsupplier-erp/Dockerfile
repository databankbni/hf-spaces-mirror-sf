FROM python:3.11-slim

WORKDIR /app

# DejaVu fonts are needed by the scanned-CoA generator (PIL text rendering)
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py seed.py runtime_gen.py start.sh ./
COPY templates ./templates

# bake the deterministic baseline into the image; make runtime dirs writable
# (the Data Generator / Simulate Activity features write to data/ and storage/)
RUN python seed.py \
    && chmod -R a+rwX /app/data /app/storage \
    && chmod +x /app/start.sh

# Hugging Face Docker Spaces route traffic to this port (see app_port in README)
ENV PORT=7860
EXPOSE 7860

CMD ["/app/start.sh"]
