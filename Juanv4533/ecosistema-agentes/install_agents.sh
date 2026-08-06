#!/bin/bash
# Instalacion de Hermes Agent y Claude Code en runtime
# Se ejecuta en el entrypoint para no hacer el build de HF demasiado pesado

set -euo pipefail

LOGFILE="/var/log/hermes/install.log"
mkdir -p /var/log/hermes

log() { echo "[$(date -u)] $*" | tee -a "$LOGFILE"; }

# ─── Hermes Agent ─────────────────────────────────────────
log "Instalando Hermes Agent..."
if [[ ! -f /home/agent/.hermes/bin/hermes ]]; then
    # Hermes install.sh puede fallar si ya existe, usar --force
    if curl -fsSL https://hermes-agent.nousresearch.com/install.sh | bash; then
        log "Hermes Agent instalado correctamente"
    else
        log "WARN: Hermes install.sh retorno error, verificando..."
        if [[ -f /home/agent/.hermes/bin/hermes ]]; then
            log "Hermes binario existe a pesar del error"
        else
            log "ERROR: Hermes no se pudo instalar"
        fi
    fi
else
    log "Hermes Agent ya instalado"
fi

# ─── Claude Code ──────────────────────────────────────────
log "Instalando Claude Code..."
if ! command -claude &>/dev/null 2>&1; then
    # Claude Code install.sh puede requerir interaccion
    if curl -fsSL https://claude.ai/install.sh | bash; then
        log "Claude Code instalado correctamente"
    else
        log "WARN: Claude Code install.sh retorno error, verificando..."
        if command -v claude &>/dev/null 2>&1; then
            log "Claude Code disponible a pesar del error"
        else
            log "ERROR: Claude Code no se pudo instalar"
        fi
    fi
else
    log "Claude Code ya instalado"
fi

# ─── Resumen ──────────────────────────────────────────────
log "=== Resumen de instalacion ==="
log "Hermes: $(command -v hermes 2>/dev/null && hermes --version 2>/dev/null || echo 'NO DISPONIBLE')"
log "Claude: $(command -v claude 2>/dev/null && claude --version 2>/dev/null || echo 'NO DISPONIBLE')"
log "PATH: $PATH"
