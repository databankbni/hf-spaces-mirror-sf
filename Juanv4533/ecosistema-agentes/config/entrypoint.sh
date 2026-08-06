#!/bin/bash
set -euo pipefail

echo "[$(date -u)] === Iniciando Ecosistema de Agentes ==="
echo "[$(date -u)] Usuario: $(whoami)"
echo "[$(date -u)] Node: $(node --version)"
echo "[$(date -u)] Python: $(python3.11 --version)"

# ─── Verificar variables requeridas ──────────────────────
MISSING=()
[[ -z "${OPENROUTER_API_KEY:-}" ]] && MISSING+=("OPENROUTER_API_KEY")

if [[ ${#MISSING[@]} -gt 0 ]]; then
    echo "[ERROR] Variables faltantes: ${MISSING[*]}"
    exit 1
fi

echo "[$(date -u)] Variables OK"

# ─── Configurar Hermes Agent (OpenRouter directo) ───────
echo "[$(date -u)] Configurando Hermes Agent..."
if [[ -f /home/agent/.hermes/config.yaml ]]; then
    # Hermes usa OpenRouter directamente
    export OPENROUTER_API_KEY="${OPENROUTER_API_KEY}"
    echo "[$(date -u)] Hermes configurado con OpenRouter"
else
    echo "[WARN] Hermes config no encontrado, saltando configuracion"
fi

# ─── Configurar Claude Code (OpenRouter) ────────────────
echo "[$(date -u)] Verificando Claude Code..."
if command -v claude &>/dev/null; then
    # Claude Code con OpenRouter: usar litellm como proxy
    # ya que Claude Code requiere formato Anthropic
    export OPENROUTER_API_KEY="${OPENROUTER_API_KEY}"
    echo "[$(date -u)] Claude Code disponible: $(claude --version 2>/dev/null || echo 'version desconocida')"
else
    echo "[WARN] Claude Code no instalado"
fi

# ─── Iniciar supervisor ──────────────────────────────────
echo "[$(date -u)] Iniciando supervisor..."
exec /usr/local/bin/supervisord \
    --nodaemon \
    --configuration /etc/supervisor/supervisord.conf \
    --logfile /var/log/supervisor/supervisord.log \
    --loglevel info
