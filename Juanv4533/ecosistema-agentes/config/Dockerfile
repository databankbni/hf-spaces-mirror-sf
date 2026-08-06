# Dockerfile - Ecosistema Completo de Agentes en Hugging Face Space
# Stack: OpenClaw + LiteLLM Proxy + Python deps + Supervisor
# Puerto requerido por HF: 7860

FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive
ENV TZ=America/Bogota
ENV PYTHONUNBUFFERED=1

# ─── Dependencias del sistema (incluyendo pip para 3.11) ──
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl wget git ca-certificates gnupg lsb-release \
    build-essential python3.11 python3.11-venv python3.11-dev python3-pip \
    jq htop procps psmisc unzip zip net-tools dnsutils \
    ripgrep ffmpeg \
    && apt-get clean && rm -rf /var/lib/apt/lists/*

# ─── Node.js v24 ──────────────────────────────────────────
RUN curl -fsSL https://deb.nodesource.com/setup_24.x | bash - \
    && apt-get install -y nodejs \
    && npm install -g npm@latest

# ─── Usuario no-root (requerido por HF) ──────────────────
RUN groupadd -g 1000 agent \
    && useradd -m -u 1000 -g agent -s /bin/bash agent

# ─── Setup Python pip (usando el pip del sistema) ────────
RUN python3.11 -m pip install --upgrade pip setuptools wheel

# ─── Directorios ──────────────────────────────────────────
RUN mkdir -p /home/agent/workspace \
    /home/agent/.openclaw \
    /home/agent/.hermes \
    /var/log/supervisor \
    /var/run \
    /etc/supervisor/conf.d

# ─── Instalar dependencias Python ─────────────────────────
RUN python3.11 -m pip install --no-cache-dir \
    'litellm[proxy]>=1.60.0' \
    supervisor \
    requests tenacity fastapi uvicorn redis httpx pydantic

# ─── Verificar que los binarios esten en PATH ─────────────
RUN ls /usr/local/bin/supervisord /usr/local/bin/litellm 2>/dev/null || \
    echo "Verificando supervisor..." && python3.11 -c "import supervisor; print('supervisor OK')" && \
    python3.11 -c "import litellm; print('litellm OK')"

# ─── Instalar uv (Python package manager para Hermes) ────
RUN curl -LsSf https://astral.sh/uv/install.sh | sh
ENV PATH="/root/.local/bin:${PATH}"

# ─── Instalar OpenClaw ────────────────────────────────────
RUN npm install -g openclaw@latest

# ─── Instalar Hermes Agent (como usuario agent) ──────────
USER agent
ENV HOME=/home/agent
RUN curl -fsSL https://hermes-agent.nousresearch.com/install.sh | bash
ENV PATH="/home/agent/.hermes/bin:/home/agent/.local/bin:${PATH}"

# ─── Instalar Claude Code (como usuario agent) ────────────
RUN curl -fsSL https://claude.ai/install.sh | bash
ENV PATH="/home/agent/.claude/bin:/home/agent/.claude/local/bin:${PATH}"

# ─── Volver a root para configuración final ────────────────
USER root

# ─── Copiar archivos de configuracion ────────────────────
COPY --chown=agent:agent litellm_config.yaml /etc/litellm/config.yaml
COPY --chown=agent:agent supervisord.conf /etc/supervisor/supervisord.conf
COPY --chown=agent:agent health_server.py /home/agent/health_server.py
COPY --chown=agent:agent entrypoint.sh /entrypoint.sh
COPY --chown=agent:agent hermes_config.yaml /home/agent/.hermes/config.yaml

RUN chmod +x /entrypoint.sh /home/agent/health_server.py

# ─── Permisos ─────────────────────────────────────────────
RUN chown -R agent:agent /home/agent /var/log/supervisor /var/run /etc/litellm

# ─── Variables de entorno ─────────────────────────────────
ENV PATH="/usr/local/bin:/usr/bin:/bin:/home/agent/.local/bin:/home/agent/.hermes/bin:/home/agent/.claude/bin"
ENV PYTHONPATH="/usr/local/lib/python3.11/dist-packages"

# ─── Puerto HF ────────────────────────────────────────────
USER agent
WORKDIR /home/agent/workspace
EXPOSE 7860

HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl -f http://localhost:7860/health || exit 1

ENTRYPOINT ["/entrypoint.sh"]
