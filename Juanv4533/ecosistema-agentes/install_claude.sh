#!/bin/bash
# Instalacion de Claude Code en runtime
# Se ejecuta en el entrypoint para evitar timeout en build de HF

set -euo pipefail

LOGFILE="/var/log/hermes/install.log"
mkdir -p /var/log/hermes

log() { echo "[$(date -u)] $*" | tee -a "$LOGFILE"; }

# ─── Claude Code ──────────────────────────────────────────
log "Instalando Claude Code..."
if command -v claude &>/dev/null 2>&1; then
    log "Claude Code ya instalado: $(claude --version 2>/dev/null || echo 'OK')"
    exit 0
fi

# Intentar instalacion con timeout
for attempt in 1 2 3; do
    log "Intento $attempt de instalacion..."
    if timeout 120 bash -c 'curl -fsSL https://claude.ai/install.sh | bash'; then
        log "Claude Code instalado correctamente"
        break
    else
        log "Intento $attempt fallo o timeout"
        if [[ $attempt -eq 3 ]]; then
            log "ERROR: No se pudo instalar Claude Code tras 3 intentos"
            exit 1
        fi
        sleep 5
    fi
done

# Verificar
if command -v claude &>/dev/null 2>&1; then
    log "OK: $(claude --version 2>/dev/null || echo 'instalado')"
else
    log "WARN: claude binario no encontrado en PATH"
    # Buscar en ubicaciones comunes
    for p in /usr/local/bin/claude /home/agent/.claude/bin/claude /home/agent/.claude/local/bin/claude; do
        if [[ -f "$p" ]]; then
            log "Encontrado en: $p"
            break
        fi
    done
fi
