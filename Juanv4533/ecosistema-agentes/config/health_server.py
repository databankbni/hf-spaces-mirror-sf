#!/usr/bin/env python3
"""Health server para Hugging Face Spaces - Puerto 7860"""
import os, sys, json, socket, logging
from datetime import datetime, timezone
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("health-server")

PORT = int(os.environ.get("PORT", "7860"))
OPENCLAW_PORT = int(os.environ.get("OPENCLAW_PORT", "18789"))
LITELLM_PORT = int(os.environ.get("LITELLM_PORT", "8080"))

def check_port(port):
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(2)
            s.connect(("127.0.0.1", port))
            return True
    except:
        return False

class HealthHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        logger.info(f"{self.client_address[0]} - {fmt % args}")

    def _send_json(self, data, status=200):
        body = json.dumps(data, indent=2, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path.rstrip("/")
        if path in ("", "/"):
            self._send_json({"service": "ecosistema-agentes", "status": "running", "timestamp": datetime.now(timezone.utc).isoformat()})
        elif path == "/health":
            services = {
                "litellm": {"port": LITELLM_PORT, "running": check_port(LITELLM_PORT)},
                "openclaw": {"port": OPENCLAW_PORT, "running": check_port(OPENCLAW_PORT)},
            }
            # Check herramientas instaladas (no requieren puerto, solo binario)
            tools = {
                "hermes": os.path.isdir("/home/agent/.hermes/bin"),
                "claude_code": os.path.isfile("/home/agent/.claude/bin/claude") or os.path.isfile("/usr/local/bin/claude"),
            }
            all_ok = all(s["running"] for s in services.values())
            health = {
                "status": "healthy" if all_ok else "degraded",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "services": services,
                "tools": tools,
                "system": {
                    "hostname": socket.gethostname(),
                    "ram_total_mb": round(os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES') / (1024*1024)) if hasattr(os, 'sysconf') else 0,
                }
            }
            self._send_json(health, 200 if all_ok else 503)
        else:
            self._send_json({"error": "not found"}, 404)

def main():
    logger.info(f"Iniciando Health Server en puerto {PORT}")
    server = HTTPServer(("0.0.0.0", PORT), HealthHandler)
    server.serve_forever()

if __name__ == "__main__":
    main()
