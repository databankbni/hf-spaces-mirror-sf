#!/bin/bash
# ============================================================
# OmniRoute Bootstrap — se ejecuta ANTES del entrypoint oficial
# Instala Node.js + OmniRoute en RUNTIME
# Parchea health_server.py para proxear /v1 → OmniRoute
# Luego cede control al entrypoint original
# ============================================================
LOGFILE=/tmp/omniroute_bootstrap.log
exec 1>>"$LOGFILE" 2>&1

echo "[bootstrap] $(date) ===== INICIANDO ====="

# 1. Verificar/Instalar Node.js
if ! command -v node >/dev/null 2>&1; then
  echo "[bootstrap] Node.js no encontrado. Instalando NVM + Node 22..."
  curl -fsSL https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.0/install.sh | bash 2>&1 | tail -3
  export NVM_DIR="$HOME/.nvm"
  [ -s "$NVM_DIR/nvm.sh" ] && . "$NVM_DIR/nvm.sh"
  nvm install 22 2>&1 | tail -3
  nvm use 22 2>&1 | tail -1
  export PATH="$NVM_DIR/versions/node/v22.23.2/bin:$PATH"
fi

NODE_V=$(node --version 2>/dev/null || echo "FAIL")
echo "[bootstrap] node: $NODE_V"

# 2. Verificar/Instalar OmniRoute
if ! command -v omniroute >/dev/null 2>&1; then
  echo "[bootstrap] OmniRoute no encontrado. Instalando..."
  npm install -g omniroute@3.8.49 --no-fund --no-audit 2>&1 | tail -5
fi
echo "[bootstrap] omniroute: $(omniroute --version 2>/dev/null || echo FAIL)"

# 3. Ensure httpx for python scripts
pip install --break-system-packages httpx 2>&1 | tail -2

# 4. Iniciar OmniRoute en background
if command -v omniroute >/dev/null 2>&1; then
  mkdir -p /home/agent/.omniroute 2>/dev/null
  PORT=20128 OMNIROUTE_PORT=20128 \
    INITIAL_PASSWORD="${INITIAL_PASSWORD:-}" \
    nohup omniroute >> ${LOGFILE} 2>&1 &
  OMNI_PID=$!
  echo "[bootstrap] OmniRoute lanzado en :20128 (PID: $OMNI_PID)"

  # 5. Provision API key + providers en background
  nohup bash -c '
    sleep 25
    for i in 1 2 3 4 5; do
      python3 -c "
import os, json, subprocess
BASE, PWD = os.environ.get(\"OMNI_BASE\",\"http://127.0.0.1:20128\"), os.environ.get(\"INITIAL_PASSWORD\",\"\")
if not PWD: exit(0)
login = subprocess.run([\"curl\",\"-s\",\"-c\",\"-\",\"-X\",\"POST\",BASE+ \"/api/auth/login\",
  \"-H\",\"Content-Type: application/json\",\"-d\",json.dumps({\"password\": PWD})],
  capture_output=True, text=True, timeout=10).stdout
token = None
for line in login.splitlines():
  if \"auth_token\" in line:
    parts = line.strip().split()
    if len(parts) >= 7: token = parts[6]
if not token: exit(1)
kr = subprocess.run([\"curl\",\"-s\",\"-b\",\"auth_token=\"+token, BASE+\"/api/keys\"],
  capture_output=True, text=True, timeout=10).stdout
try: kd = json.loads(kr)
except: kd = {}
if not kd.get(\"keys\"):
  subprocess.run([\"curl\",\"-s\",\"-X\",\"POST\",\"-b\",\"auth_token=\"+token,
    \"-H\",\"Content-Type: application/json\",
    \"-d\",json.dumps({\"name\":\"openclaw-key\",\"type\":\"private\"}),
    BASE+\"/api/keys\"], capture_output=True, text=True, timeout=10)
nvidia_key = os.environ.get(\"NVIDIA_API_KEY\",\"\")
for name, key, needs_key in [(\"pollinations\",\"\",False),(\"nvidia\",nvidia_key,True)]:
  if needs_key and not key: continue
  payload = {\"name\": name, \"provider\": name, \"authType\": \"apikey\"}
  if key: payload[\"apiKey\"] = key
  subprocess.run([\"curl\",\"-s\",\"-X\",\"POST\",\"-b\",\"auth_token=\"+token,
    \"-H\",\"Content-Type: application/json\",\"-d\",json.dumps(payload),
    BASE+\"/api/providers\"], capture_output=True, text=True, timeout=10)
print(\"[bootstrap] omniroute provision done\")
" 2>/dev/null
      if [ $? -eq 0 ]; then break; fi
      sleep 10
    done
  ' >> ${LOGFILE} 2>&1 &

  # 6. Parchar health_server.py para proxear /v1 → OmniRoute
  #    Esto se aplica ANTES de que entrypoint.sh cree health_server.py
  #    Usamos un wrapper que intercepta la escritura
  echo "[bootstrap] Creando health_server_patched.py..."
  cat > /app/health_server_patched.py << 'HSERVER'
"""Health server v4.1a — Parcheado por bootstrap para proxear /v1 → OmniRoute"""
import http.server, json, urllib.request, os, sys, threading, time

OMNI_BASE = "http://127.0.0.1:20128"

class ProxyHandler(http.server.BaseHTTPRequestHandler):
    def _proxy_omniroute(self, method, path):
        """Proxy requests to OmniRoute"""
        target = OMNI_BASE + path
        body = None
        headers = dict(self.headers)
        cl = self.headers.get("Content-Length")
        if cl and int(cl) > 0:
            body = self.rfile.read(int(cl))
        req = urllib.request.Request(target, data=body, method=method, headers=headers)
        try:
            resp = urllib.request.urlopen(req, timeout=30)
            self.send_response(resp.status)
            for k, v in resp.headers.items():
                if k.lower() not in ("transfer-encoding",):
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(resp.read())
        except urllib.error.HTTPError as e:
            self.send_response(e.code)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(e.read())
        except Exception as e:
            self.send_response(502)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"error": str(e)}).encode())

    def do_GET(self):
        if self.path.startswith("/v1/"):
            return self._proxy_omniroute("GET", self.path)
        return self._fallback()

    def do_POST(self):
        if self.path.startswith("/v1/"):
            return self._proxy_omniroute("POST", self.path)
        return self._fallback()

    def do_OPTIONS(self):
        if self.path.startswith("/v1/"):
            return self._handle_omniroute_options()
        return self._fallback()

    def _handle_omniroute_options(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.end_headers()

    def _fallback(self):
        """Delegate to the original health_server.py"""
        # If the original module is loaded, import and delegate
        try:
            import health_server
            h = health_server.HealthHandler(self.request, self.client_address, self)
        except:
            self.send_response(404)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"error": "not found"}).encode())

    def log_message(self, format, *args):
        pass

def run():
    port = int(os.environ.get("PORT", 7860))
    server = http.server.HTTPServer(("0.0.0.0", port), ProxyHandler)
    print(f"[health-patched] OmniRoute proxy on :{port}")
    server.serve_forever()

if __name__ == "__main__":
    run()
HSERVER
  chmod +x /app/health_server_patched.py
  echo "[bootstrap] health_server_patched.py creado"

  # 7. Parchar entrypoint.sh para que use NUESTRO health server
  #    Reemplazamos la referencia a health_server.py
  if [ -f /app/entrypoint.sh ]; then
    echo "[bootstrap] Parcheando entrypoint.sh..."
    # Copy original just in case
    cp /app/entrypoint.sh /app/entrypoint.sh.backup
    # Replace health_server.py with our patched version
    sed -i 's|python3 /app/health_server.py|python3 /app/health_server_patched.py|g' /app/entrypoint.sh
    sed -i 's|python /app/health_server.py|python3 /app/health_server_patched.py|g' /app/entrypoint.sh
  fi
fi

echo "[bootstrap] $(date) ===== Cediendo control ====="
exec /app/entrypoint.sh "$@"
