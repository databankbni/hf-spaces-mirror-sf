#!/bin/bash
# ============================================================
# Entrypoint v2.1 — Runtime Install + Process Monitor
# ============================================================

LOG="/tmp/entrypoint.log"
exec > >(tee -a "$LOG") 2>&1

echo "=== Iniciando HF Space v2.1 ($(date)) ==="

# 1. Verificar API key
if [ -z "$OPENROUTER_API_KEY" ]; then
    echo "ERROR: OPENROUTER_API_KEY no configurada"
    exit 1
fi
echo "API key OK (${#OPENROUTER_API_KEY} chars)"

# ── PATH completo para todo ──
export PATH="/home/agent/.local/bin:/usr/local/bin:/usr/bin:/bin:$PATH"

# 2. Verificar/Instalar Claude Code
CLAUDE_BIN="/home/agent/.local/bin/claude"
if [ ! -f "$CLAUDE_BIN" ]; then
    echo "Claude Code no disponible. Instalando..."
    su - agent -c 'curl -fsSL https://claude.ai/install.sh | bash' 2>&1 | tail -5
    if [ -f "$CLAUDE_BIN" ]; then
        echo "✅ Claude Code instalado"
    else
        echo "⚠️ Claude Code no instalado (continuando sin él)"
    fi
else
    echo "✅ Claude Code OK ($($CLAUDE_BIN --version 2>&1 | head -1))"
fi

# 3. Verificar/Instalar Hermes (múltiples métodos)
HERMES_BIN="/home/agent/.local/bin/hermes"
if [ ! -f "$HERMES_BIN" ]; then
    echo "Hermes no disponible. Instalando..."

    # Método 1: install.sh oficial (--skip-browser ahorra 40MB)
    echo "  → Método 1: install.sh oficial (--skip-browser)..."
    su - agent -c 'curl -fsSL https://hermes-agent.nousresearch.com/install.sh | bash -s -- --skip-browser' 2>&1 | tail -10

    if [ -f "$HERMES_BIN" ]; then
        echo "✅ Hermes instalado (install.sh)"
    else
        # Método 2: pip directo (fallback)
        echo "  → Método 2: pip install --break-system-packages..."
        su - agent -c 'pip install hermes-agent --break-system-packages --quiet' 2>&1

        if [ -f "$HERMES_BIN" ]; then
            echo "✅ Hermes instalado (pip)"
        else
            # Método 3: uv tool install (otro fallback)
            echo "  → Método 3: uv tool install hermes-agent..."
            su - agent -c 'uv tool install hermes-agent --force' 2>&1

            if [ -f "$HERMES_BIN" ]; then
                echo "✅ Hermes instalado (uv)"
            else
                echo "❌ HERMES NO INSTALADO — ningún método funcionó"
                echo "Diagnóstico:"
                ls -la /home/agent/.local/bin/ 2>&1
                find /home/agent -name "hermes" -type f 2>/dev/null
                which hermes 2>&1
            fi
        fi
    fi
else
    echo "✅ Hermes OK ($($HERMES_BIN --version 2>&1 | head -1))"
fi

# 4. Configurar Hermes
mkdir -p /home/agent/.hermes
echo "OPENROUTER_API_KEY=$OPENROUTER_API_KEY" > /home/agent/.hermes/.env
if [ -n "$TELEGRAM_BOT_TOKEN" ]; then
    echo "TELEGRAM_BOT_TOKEN=$TELEGRAM_BOT_TOKEN" >> /home/agent/.hermes/.env
    echo "TELEGRAM_ALLOWED_USERS=8257274062" >> /home/agent/.hermes/.env
    echo "Telegram configurado (user: 8257274062)"
fi
python3 << 'PYEOF'
import os
with open('/app/hermes_config.yaml', 'r') as f:
    content = f.read()
content = content.replace('${OPENROUTER_API_KEY}', os.environ['OPENROUTER_API_KEY'])
with open('/home/agent/.hermes/config.yaml', 'w') as f:
    f.write(content)
PYEOF
chown -R agent:agent /home/agent/.hermes
echo "Hermes configurado"

# 5. Configurar Claude Code
mkdir -p /home/agent/.claude
cat > /home/agent/.claude/settings.json << 'EOF'
{
  "env": {
    "ANTHROPIC_BASE_URL": "http://localhost:8080",
    "ANTHROPIC_API_KEY": "proxy",
    "ANTHROPIC_MODEL": "nvidia/nemotron-3-ultra-550b-a55b:free",
    "FALLBACK_MODEL": "tencent/hy3:free"
  },
  "model": "nvidia/nemotron-3-ultra-550b-a55b:free"
}
EOF
chown -R agent:agent /home/agent/.claude
echo "Claude Code configurado"

# 6. Preparar proxy con API key real
python3 << 'PYEOF'
import os
with open('/app/anthropic_proxy.py', 'r') as f:
    content = f.read()
content = content.replace('PLACEHOLDER_OPENROUTER_KEY', os.environ['OPENROUTER_API_KEY'])
with open('/app/anthropic_proxy_active.py', 'w') as f:
    f.write(content)
PYEOF
if [ $? -eq 0 ]; then echo "Proxy preparado"; else echo "ERROR: No se pudo preparar el proxy"; exit 1; fi

# 7. Exportar variables de entorno
export OPENROUTER_API_KEY
export ANTHROPIC_BASE_URL
export ANTHROPIC_API_KEY
export ANTHROPIC_MODEL
export FALLBACK_MODEL
export HERMES_HOME
export PROXY_PORT=8080
export PATH="/home/agent/.local/bin:/usr/local/bin:/usr/bin:/bin:$PATH"

# 8. Iniciar proxy en background
echo "Iniciando proxy v2.1 en puerto 8080..."
python3 /app/anthropic_proxy_active.py &
PROXY_PID=$!
echo "Proxy PID: $PROXY_PID"

# 9. Esperar a que el proxy responda
echo "Esperando proxy..."
for i in $(seq 1 15); do
    if python3 -c "import urllib.request; urllib.request.urlopen('http://localhost:8080/health', timeout=2)" 2>/dev/null; then
        echo "Proxy listo! (intento $i)"
        break
    fi
    sleep 2
done

# 10. Iniciar health server en background
echo "Iniciando health server v2.1 en puerto 7860..."
python3 /app/health_server.py &
HEALTH_PID=$!
echo "Health server PID: $HEALTH_PID"

# 11. Lanzar proceso monitor en background
(
    while true; do
        sleep 30
        if ! kill -0 $PROXY_PID 2>/dev/null; then
            echo "[monitor] Proxy caido! Reiniciando..."
            python3 /app/anthropic_proxy_active.py &
            PROXY_PID=$!
            echo "[monitor] Nuevo proxy PID: $PROXY_PID"
        fi
        if ! kill -0 $HEALTH_PID 2>/dev/null; then
            echo "[monitor] Health server caido! Reiniciando..."
            python3 /app/health_server.py &
            HEALTH_PID=$!
            echo "[monitor] Nuevo health PID: $HEALTH_PID"
        fi
    done
) &
MONITOR_PID=$!
echo "Process monitor PID: $MONITOR_PID"

# 12. Iniciar Hermes como proceso principal
if [ -f "$HERMES_BIN" ]; then
    echo "Iniciando Hermes como proceso principal..."
    su - agent -c "export PATH=/home/agent/.local/bin:/usr/local/bin:/usr/bin:/bin; export OPENROUTER_API_KEY=$OPENROUTER_API_KEY; export FALLBACK_MODEL=$FALLBACK_MODEL; HERMES_HOME=/home/agent/.hermes $HERMES_BIN gateway run" &
    HERMES_PID=$!
    echo "Hermes PID: $HERMES_PID"
else
    echo "⚠️ Hermes no instalado — continuando sin Hermes"
    HERMES_PID=0
fi

# 13. Wait loop: si Hermes muere, esperar y reiniciar
while true; do
    if [ "$HERMES_PID" -gt 0 ] 2>/dev/null; then
        wait $HERMES_PID 2>/dev/null
        EXIT_CODE=$?
        echo "Hermes termino con codigo $EXIT_CODE — reiniciando en 5s..."
    else
        sleep 30
        if [ -f "$HERMES_BIN" ]; then
            echo "Hermes aparecio, iniciando..."
            HERMES_PID=0
        else
            sleep 5
            continue
        fi
    fi
    sleep 5
    if [ -f "$HERMES_BIN" ]; then
        su - agent -c "export PATH=/home/agent/.local/bin:/usr/local/bin:/usr/bin:/bin; export OPENROUTER_API_KEY=$OPENROUTER_API_KEY; export FALLBACK_MODEL=$FALLBACK_MODEL; HERMES_HOME=/home/agent/.hermes $HERMES_BIN gateway run" &
        HERMES_PID=$!
        echo "Nuevo Hermes PID: $HERMES_PID"
    else
        echo "Hermes aun no disponible, reintentando en 30s..."
        HERMES_PID=0
    fi
done