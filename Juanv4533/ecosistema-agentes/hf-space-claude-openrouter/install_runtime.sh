#!/bin/bash
# ============================================================
# Runtime install: Claude Code + Hermes Agent
# Se ejecuta si el build de HF Space timeout en las descargas
# ============================================================
set -e

echo "⚙️ Instalando en runtime (fallback de build)..."

# Claude Code
if [ ! -f /home/agent/.local/bin/claude ]; then
    echo "  → Instalando Claude Code..."
    su - agent -c "curl -fsSL https://claude.ai/install.sh | bash"
    echo "  ✅ Claude Code instalado"
else
    echo "  ✅ Claude Code ya disponible"
fi

# Hermes Agent
if [ ! -f /home/agent/.local/bin/hermes ]; then
    echo "  → Instalando Hermes Agent (--skip-browser)..."
    su - agent -c "curl -fsSL https://hermes-agent.nousresearch.com/install.sh | bash -s -- --skip-browser"
    echo "  ✅ Hermes Agent instalado"
else
    echo "  ✅ Hermes Agent ya disponible"
fi

echo "✅ Instalación runtime completada"
