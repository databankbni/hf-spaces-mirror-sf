# ══════════════════════════════════════════════════════════════════════════════
# Multi-stage Dockerfile — isolated Eximple Agent for Hugging Face Spaces
# ══════════════════════════════════════════════════════════════════════════════

# ── Stage 1: Builder ──────────────────────────────────────────────────────────
FROM python:3.11-slim AS builder

WORKDIR /app

RUN apt-get update && apt-get install -y \
    build-essential \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Copy project configuration and sync dependencies
COPY pyproject.toml .
RUN uv sync --no-dev --no-install-project


# ── Stage 2: Runtime ──────────────────────────────────────────────────────────
FROM python:3.11-slim AS runtime

WORKDIR /app

# Install supervisor and runtime dependencies
RUN apt-get update && apt-get install -y \
    supervisor \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Install uv in runtime
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Copy virtual environment from builder stage
COPY --from=builder /app/.venv /app/.venv

# Copy codebase
COPY pyproject.toml .
COPY uv.lock .
COPY agents/ ./agents/
COPY eximple-knowledge-base/ ./eximple-knowledge-base/
COPY backend_server.py .
COPY db.py .
COPY notify.py .
COPY calendar_tools.py .
COPY supervisord.conf .

# Copy and setup entrypoint script
COPY entrypoint.sh .
RUN chmod +x entrypoint.sh

# Environment settings
ENV PATH=/app/.venv/bin:$PATH
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV VIRTUAL_ENV=/app/.venv

# Hugging Face Spaces default port
EXPOSE 7860

# Run entrypoint.sh to extract GCP credentials, then start supervisord
ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["sh", "-c", "/usr/bin/supervisord -c /app/supervisord.conf || (cat /tmp/supervisord.log && exit 1)"]
