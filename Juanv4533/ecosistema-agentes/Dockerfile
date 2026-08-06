# ============================================================
# HF Space: Claude Code + Hermes Agent + Anthropic Proxy + OpenRouter
# Optimizado: Multi-stage build, sin Node.js, capas de caché
# ============================================================

# ── CACHE_BUST: solo para capas que deben invalidarse ──
ARG CACHE_BUST=202607092100

# ============================================================
# STAGE 1: Python dependencies (cacheable por separado)
# ============================================================
FROM python:3.11-slim AS python-deps
RUN pip install --no-cache-dir httpx supabase lancedb pyarrow numpy sentence-transformers

# ============================================================
# STAGE 2: Imagen final
# ============================================================
FROM python:3.11-slim

# Evitar prompts interactivos
ENV DEBIAN_FRONTEND=noninteractive
ENV LANG=C.UTF-8 LC_ALL=C.UTF-8

# ============================================================
# 1. Sistema base — solo lo esencial (sin Node.js, ahorra ~100MB)
# ============================================================
RUN apt-get update && apt-get install -y --no-install-recommends \
    bash \
    curl \
    wget \
    git \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean

# ============================================================
# 2. Usuario agent (los install.sh usan $HOME)
# ============================================================
RUN useradd -m -s /bin/bash agent && \
    usermod -aG sudo agent && \
    echo "agent ALL=(ALL) NOPASSWD:ALL" >> /etc/sudoers

# ============================================================
# 3. Variables de entorno base
# ============================================================
ENV OPENROUTER_API_KEY=""
ENV OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
ENV ANTHROPIC_BASE_URL=http://localhost:8080
ENV ANTHROPIC_API_KEY=""
ENV ANTHROPIC_MODEL=nvidia/nemotron-3-ultra-550b-a55b:free
ENV HERMES_HOME=/home/agent/.hermes
ENV PORT=7860
ENV PROXY_PORT=8080

# ============================================================
# 4. Dependencias Python (desde stage 1)
# ============================================================
ARG CACHE_BUST_PROXY
COPY --from=python-deps /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=python-deps /usr/local/bin /usr/local/bin
# Download sentence transformer model during build to avoid runtime download
RUN python3 -c "from sentence_transformers import SentenceTransformer; SentenceTransformer(\"sentence-transformers/all-MiniLM-L6-v2\")"

# ============================================================
# 5. Verificar Python y dependencias
# ============================================================
RUN python3 -c "import httpx; print('httpx OK')"

# ============================================================
# 6. Instalar Claude Code (como USER agent)
#    ARG CACHE_BUST fuerza rebuild si cambia
# ============================================================
ARG CACHE_BUST_CLAUDE=${CACHE_BUST}
USER agent
RUN curl -fsSL https://claude.ai/install.sh | bash || \
    echo "CLAUDE_INSTALL_FAILED_RUNTIME_FALLBACK"
RUN if [ -f /home/agent/.local/bin/claude ]; then \
        /home/agent/.local/bin/claude --version; \
    else \
        echo "Claude Code no instalado en build"; \
    fi

# ============================================================
# 7. Instalar Hermes Agent (como USER agent)
# ============================================================
ARG CACHE_BUST_HERMES=${CACHE_BUST}
RUN curl -fsSL https://hermes-agent.nousresearch.com/install.sh | bash || \
    echo "HERMES_INSTALL_FAILED_RUNTIME_FALLBACK"
RUN if [ -f /home/agent/.local/bin/hermes ]; then \
        /home/agent/.local/bin/hermes --version; \
    else \
        echo "Hermes no instalado en build"; \
    fi

# ============================================================
# 8. Copiar archivos de configuración (después de las instalaciones)
# ============================================================
USER root
COPY hf-space-claude-openrouter/hermes_config.yaml /app/hermes_config.yaml
COPY hf-space-claude-openrouter/hermes_config.yaml /home/agent/.hermes/config.yaml
COPY hf-space-claude-openrouter/entrypoint.sh /app/entrypoint.sh
COPY hf-space-claude-openrouter/health_server.py /app/health_server.py
COPY hf-space-claude-openrouter/test_integration.py /app/test_integration.py
COPY hf-space-claude-openrouter/install_runtime.sh /app/install_runtime.sh
COPY hf-space-claude-openrouter/start_hermes.sh /app/start_hermes.sh
COPY hf-space-claude-openrouter/anthropic_proxy.py /app/anthropic_proxy.py
COPY hf-space-claude-openrouter/shared-memory.json /app/shared-memory.json
COPY hf-space-claude-openrouter/update_memory.py /app/update_memory.py
COPY hf-space-claude-openrouter/claude_settings.json /home/agent/.claude/settings.json

RUN chmod +x /app/entrypoint.sh /app/install_runtime.sh /app/start_hermes.sh \
    /app/health_server.py /app/test_integration.py

# Directorio settings
RUN mkdir -p /home/agent/.claude && \
    chown -R agent:agent /home/agent/.claude

# ============================================================
# 9. Puertos
# ============================================================
EXPOSE 7860 8080

# ============================================================
# 10. Entrypoint
# ============================================================
WORKDIR /app
ENTRYPOINT ["/app/entrypoint.sh"]
