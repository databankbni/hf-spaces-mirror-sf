# Rebuild trigger 20260806-debian-bookworm
# ============================================================
# HF Space: Claude Code + Hermes Agent + Anthropic Proxy + OpenRouter
# Base: debian:bookworm-slim (fuerza cache miss completo)
# OmniRoute instalado en RUNTIME por bootstrap.sh
# ============================================================

# ── CACHE_BUST: fuerza rebuild completo ──
ARG CACHE_BUST=202608060045
ARG CACHE_BUST_CLAUDE=${CACHE_BUST}
ARG CACHE_BUST_HERMES=${CACHE_BUST}
ARG CACHE_BUST_PROXY=${CACHE_BUST}

# ── Stage 1: Dependencias Python ──
FROM python:3.12-slim AS python-deps
RUN pip install --no-cache-dir httpx 2>&1 | tail -3

# ── Stage 2: Imagen final ──
FROM debian:bookworm-slim

LABEL maintainer="OpenClaw Agent"
LABEL description="HF Space: multi-agent ecosystem with OmniRoute runtime install"

# ── Instalar solo lo mínimo (Node.js via NVM en bootstrap) ──
RUN apt-get update && apt-get install -y --no-install-recommends \
    bash \
    curl \
    wget \
    git \
    ca-certificates \
    python3 \
    python3-pip \
    python3-venv \
    xz-utils \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean

# ── Crear usuario agent (UID 1000, requerido por HF Spaces) ──
RUN useradd -m -u 1000 agent 2>/dev/null || true
RUN mkdir -p /home/agent && chown agent:agent /home/agent 2>/dev/null || true

# ── Copiar Python de stage1 ──
COPY --from=python-deps /usr/local/lib/python3.12/site-packages/ /usr/local/lib/python3.12/site-packages/

# ── Copiar archivos de la aplicación (EXCEPTO entrypoint.sh que space_guard modifica) ──
WORKDIR /app
COPY *.py *.sh *.json *.yaml *.toml /app/ 2>/dev/null || true
COPY anthropic_proxy.py /app/anthropic_proxy.py
COPY health_server.py /app/health_server.py
COPY test_integration.py /app/test_integration.py
COPY omniroute_bootstrap.sh /app/omniroute_bootstrap.sh
COPY entrypoint.sh /app/entrypoint.sh
COPY install_runtime.sh /app/install_runtime.sh 2>/dev/null || true
COPY start_hermes.sh /app/start_hermes.sh 2>/dev/null || true
COPY hermes_config.yaml /app/hermes_config.yaml 2>/dev/null || true
COPY claude_settings.json /app/claude_settings.json 2>/dev/null || true

# ── Entrypoint: bootstrap (instala Node.js + OmniRoute) → entrypoint.sh ──
RUN chmod +x /app/omniroute_bootstrap.sh /app/entrypoint.sh /app/*.py 2>/dev/null
ENTRYPOINT ["/app/omniroute_bootstrap.sh"]
