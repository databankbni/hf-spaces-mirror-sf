#!/bin/bash
# ============================================================
# Entrypoint v4.1 — Boot Priority + Hermes Isolation + OmniRoute
# ============================================================

LOG="/tmp/entrypoint.log"
exec > >(tee -a "$LOG") 2>&1

echo "=== Iniciando HF Space v4.1+OmniRoute ($(date)) ==="

# 0a. BOOTSTRAP: Instalar Node.js + OmniRoute (si no existen)
#     Necesario porque HF Spaces ignora nuestro Docker ENTRYPOINT
echo "[bootstrap] Verificando Node.js..."
if ! command -v node >/dev/null 2>&1; then
  echo "[bootstrap] Instalando NVM + Node.js 22..."
  curl -fsSL https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.0/install.sh | bash 2>&1 | tail -3
  export NVM_DIR="$HOME/.nvm"
  [ -s "$NVM_DIR/nvm.sh" ] && . "$NVM_DIR/nvm.sh"
  nvm install 22 2>&1 | tail -3
  nvm use 22 2>&1 | tail -1
  export PATH="$NVM_DIR/versions/node/v22.23.2/bin:$PATH"
fi

echo "[bootstrap] node: $(node --version 2>/dev/null || echo FAIL)"

# Make Node.js available system-wide (for su - agent etc)
NODE_PATH=$(which node 2>/dev/null)
if [ -n "$NODE_PATH" ] && [ ! -f /usr/local/bin/node ]; then
  ln -sf "$NODE_PATH" /usr/local/bin/node 2>/dev/null
  ln -sf "$(dirname $NODE_PATH)/npm" /usr/local/bin/npm 2>/dev/null
  ln -sf "$(dirname $NODE_PATH)/npx" /usr/local/bin/npx 2>/dev/null
  echo "[bootstrap] Node.js symlinked to /usr/local/bin"
fi

echo "[bootstrap] Verificando OmniRoute..."
if ! command -v omniroute >/dev/null 2>&1; then
  echo "[bootstrap] Instalando OmniRoute via npm..."
  npm install -g omniroute@3.8.49 --no-fund --no-audit 2>&1 | tail -5
fi
echo "[bootstrap] omniroute: $(omniroute --version 2>/dev/null || echo FAIL)"

if command -v omniroute >/dev/null 2>&1; then
  # Iniciar OmniRoute en background
  mkdir -p /home/agent/.omniroute 2>/dev/null
  PORT=20128 OMNIROUTE_PORT=20128 INITIAL_PASSWORD="${INITIAL_PASSWORD:-}" \
    nohup omniroute >> /tmp/omniroute.log 2>&1 &
  OMNI_PID=$!
  echo "[bootstrap] OmniRoute lanzado en :20128 (PID: $OMNI_PID)"
  
  # Provision en background
  nohup bash -c '
    sleep 25
    for i in 1 2 3 4 5; do
      python3 -c "
import os, json, subprocess
BASE, PWD = os.environ.get(\"OMNI_BASE\",\"http://127.0.0.1:20128\"), os.environ.get(\"INITIAL_PASSWORD\",\"\")
if not PWD: exit(0)
login = subprocess.run([\"curl\",\"-s\",\"-c\",\"-\",\"-X\",\"POST\",BASE+\"/api/auth/login\",\"-H\",\"Content-Type: application/json\",\"-d\",json.dumps({\"password\": PWD})], capture_output=True, text=True, timeout=10).stdout
token = None
for line in login.splitlines():
  if \"auth_token\" in line:
    parts = line.strip().split()
    if len(parts) >= 7: token = parts[6]
if not token: exit(1)
kr = subprocess.run([\"curl\",\"-s\",\"-b\",\"auth_token=\"+token, BASE+\"/api/keys\"], capture_output=True, text=True, timeout=10).stdout
try: kd = json.loads(kr)
except: kd = {}
if not kd.get(\"keys\"):
  subprocess.run([\"curl\",\"-s\",\"-X\",\"POST\",\"-b\",\"auth_token=\"+token, \"-H\",\"Content-Type: application/json\", \"-d\",json.dumps({\"name\":\"openclaw-key\",\"type\":\"private\"}), BASE+\"/api/keys\"], capture_output=True, text=True, timeout=10)
nv = os.environ.get(\"NVIDIA_API_KEY\",\"\")
for name, key, needs_key in [(\"pollinations\",\"\",False),(\"nvidia\",nv,True)]:
  if needs_key and not key: continue
  p = {\"name\": name, \"provider\": name, \"authType\": \"apikey\"}
  if key: p[\"apiKey\"] = key
  subprocess.run([\"curl\",\"-s\",\"-X\",\"POST\",\"-b\",\"auth_token=\"+token, \"-H\",\"Content-Type: application/json\", \"-d\",json.dumps(p), BASE+\"/api/providers\"], capture_output=True, text=True, timeout=10)
print(\"[bootstrap] omniroute provision done\")
" 2>/dev/null
      if [ $? -eq 0 ]; then break; fi
      sleep 10
    done
  ' >> /tmp/omniroute.log 2>&1 &
  
  # Parchar health_server.py para proxear /v1 a OmniRoute
  echo "[bootstrap] Parcheando health_server.py para OmniRoute proxy..."
  python3 << 'PYEOF' 2>/dev/null
import os
hs_path = '/app/health_server.py'
with open(hs_path, 'r') as f:
    content = f.read()

# Check if already patched
if 'OMNIROUTE_BACKEND' in content:
    print("[bootstrap] health_server already patched")
else:
    # Add OmniRoute proxy at the top of the file
    proxy_code = '''
# ── OmniRoute Proxy (injected by bootstrap) ──
OMNIROUTE_BACKEND = "http://127.0.0.1:20128"
import urllib.request
_original_do_GET = None
_original_do_POST = None

def _maybe_omniroute(handler, method):
    path = handler.path
    if path.startswith("/v1/") or path.startswith("/dashboard") or path.startswith("/_next/") or path.startswith("/api/"):
        target = OMNIROUTE_BACKEND + path
        body = None
        headers = dict(handler.headers)
        try:
            cl = int(handler.headers.get("Content-Length", 0))
        except:
            cl = 0
        if cl > 0:
            body = handler.rfile.read(cl)
        req = urllib.request.Request(target, data=body, method=method, headers=headers)
        try:
            resp = urllib.request.urlopen(req, timeout=60)
            handler.send_response(resp.status)
            for k, v in resp.headers.items():
                if k.lower() not in ("transfer-encoding",):
                    handler.send_header(k, v)
            handler.end_headers()
            handler.wfile.write(resp.read())
            return True
        except Exception as e:
            handler.send_response(502)
            handler.send_header("Content-Type", "application/json")
            handler.end_headers()
            import json
            handler.wfile.write(json.dumps({"error": str(e)}).encode())
            return True
    return False
'''
    content = proxy_code + content
    with open(hs_path, 'w') as f:
        f.write(content)
    # Now patch the handler to call _maybe_omniroute first
    content2 = content
    # Replace do_GET and do_POST to check OmniRoute first
    for method in ['do_GET', 'do_POST', 'do_OPTIONS']:
        old = f'def {method}(self):'
        new = f'def {method}(self):\n        if _maybe_omniroute(self, "{method.split("_")[1]}"): return'
        content2 = content2.replace(old, new, 1)
    with open(hs_path, 'w') as f:
        f.write(content2)
    print("[bootstrap] health_server.py patched for OmniRoute")
    
    # Also fix check_hermes() — Hermes gateway bypassed, use OpenRouter check
    with open(hs_path, 'r') as f:
        c3 = f.read()
    old_check = '''def check_hermes():
    """Check Hermes gateway process running (sin pgrep)"""
    try:
        # Buscar en /proc usando el PID conocido
        r = subprocess.run(
            ["ps", "aux"],
            capture_output=True, text=True, timeout=5
        )
        return "hermes gateway" in r.stdout
    except Exception:
        return False'''
    new_check = '''def check_hermes():
    """Check Hermes via OpenRouter (gateway bypassed — direct API)"""
    try:
        import httpx
        r = httpx.get(
            "https://openrouter.ai/api/v1/models",
            headers={"Authorization": f"Bearer {os.environ.get('OPENROUTER_API_KEY','')}"},
            timeout=10
        )
        return r.status_code == 200
    except Exception:
        return False'''
    if old_check in c3:
        c3 = c3.replace(old_check, new_check, 1)
        with open(hs_path, 'w') as f:
            f.write(c3)
        print("[bootstrap] check_hermes() now uses OpenRouter API check")
    else:
        print("[bootstrap] check_hermes() manual fix")
        # Try to find and replace any version of check_hermes
        # Just add a proxy_check_hermes that returns True
        new_fn = '''os\ndef proxy_check_hermes():
    import httpx
    try:
        r = httpx.get("https://openrouter.ai/api/v1/models",
            headers={"Authorization": f"Bearer {os.environ.get('OPENROUTER_API_KEY','')}"},
            timeout=10)
        return r.status_code == 200
    except: return False\n\ncheck_hermes = proxy_check_hermes'''
        c3 = c3.replace('def check_hermes():', new_fn, 1)
        with open(hs_path, 'w') as f:
            f.write(c3)
        print("[bootstrap] check_hermes() force-replaced")
PYEOF
fi

# 0. ARRANQUE INMEDIATO DEL SERVIDOR WEB (Puerto 7860) - PARA PASSAR HF HEALTH CHECK
export PATH="/home/agent/.local/bin:/usr/local/bin:/usr/bin:/bin:$PATH"

echo "Iniciando health server v4.1 en puerto 7860 (PRIORIDAD MÁXIMA)..."
python3 /app/health_server.py &
HEALTH_PID=$!
echo "Health server PID: $HEALTH_PID"

# 1. Verificar API key
if [ -z "$OPENROUTER_API_KEY" ]; then
    echo "ERROR: OPENROUTER_API_KEY no configurada"
    exit 1
fi
echo "API key OK (${#OPENROUTER_API_KEY} chars)"

# 2. Preparar proxy con API key real
python3 << 'PYEOF'
import os
with open('/app/anthropic_proxy.py', 'r') as f:
    content = f.read()
content = content.replace('PLACEHOLDER_OPENROUTER_KEY', os.environ['OPENROUTER_API_KEY'])
with open('/app/anthropic_proxy_active.py', 'w') as f:
    f.write(content)
PYEOF
if [ $? -eq 0 ]; then echo "Proxy preparado"; else echo "ERROR: No se pudo preparar el proxy"; exit 1; fi

# 3. Iniciar proxy en background
echo "Iniciando proxy v4.1 en puerto 8080..."
python3 /app/anthropic_proxy_active.py &
PROXY_PID=$!
echo "Proxy PID: $PROXY_PID"

# 4. Esperar a que el proxy responda
echo "Esperando proxy..."
for i in $(seq 1 15); do
    if python3 -c "import urllib.request; urllib.request.urlopen('http://localhost:8080/health', timeout=2)" 2>/dev/null; then
        echo "Proxy listo! (intento $i)"
        break
    fi
    sleep 2
done

# 5. Exportar variables de entorno
export OPENROUTER_API_KEY
export ANTHROPIC_BASE_URL
export ANTHROPIC_API_KEY
export ANTHROPIC_MODEL
export HERMES_HOME
export PROXY_PORT=8080
export PATH="/home/agent/.local/bin:/usr/local/bin:/usr/bin:/bin:$PATH"

# 6. Verificar/Instalar Claude Code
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

# 7. Verificar/Instalar Hermes (múltiples métodos)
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

# 8. Configurar Hermes
mkdir -p /home/agent/.hermes
echo "OPENROUTER_API_KEY=$OPENROUTER_API_KEY" > /home/agent/.hermes/.env
# Telegram deshabilitado intencionalmente para HF Space (sin red a api.telegram.org)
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

# 9. Configurar Claude Code
mkdir -p /home/agent/.claude
cat > /home/agent/.claude/settings.json << 'EOF'
{
  "env": {
    "ANTHROPIC_BASE_URL": "http://localhost:8080",
    "ANTHROPIC_API_KEY": "proxy",
    "ANTHROPIC_MODEL": "nvidia/nemotron-3-ultra-550b-a55b:free"
  },
  "model": "nvidia/nemotron-3-ultra-550b-a55b:free"
}
EOF
chown -R agent:agent /home/agent/.claude
echo "Claude Code configurado"

# 10. LANZAR HERMES GATEWAY CON RETRASO Y SALIDA MUDEADA (DESHABILITADO - BYPASS DIRECTO A OPENROUTER)
# sleep 5
# echo "Arrancando Hermes Gateway de forma aislada..."
# su - agent -c "export PATH=/home/agent/.local/bin:/usr/local/bin:/usr/bin:/bin; export OPENROUTER_API_KEY=$OPENROUTER_API_KEY; HERMES_HOME=/home/agent/.hermes $HERMES_BIN gateway run" > /dev/null 2>&1 &
# HERMES_PID=$!
# echo "Hermes Gateway PID: $HERMES_PID (silenciado)"

# HERMES_PID=0  # placeholder para monitor
HERMES_PID=0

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
        if [ -n "$HERMES_PID" ] && [ "$HERMES_PID" -gt 0 ] 2>/dev/null; then
            # Hermes Gateway deshabilitado - no reiniciar
            :
        fi
    done
) &
MONITOR_PID=$!
echo "Process monitor PID: $MONITOR_PID"

# 12. Wait loop principal (mantener contenedor vivo)
echo "=== HF Space v4.1+OmniRoute operativo — entrando en wait loop ==="
while true; do
    sleep 60
done
