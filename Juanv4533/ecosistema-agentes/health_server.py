#!/usr/bin/env python3
"""
Health server v2.1 — Threaded, retry exponencial, cache-aware.
Puerto 7860 (HF Spaces).
"""
import http.server, json, os, subprocess, threading, time, random, logging
from datetime import datetime
from http.server import HTTPServer
from socketserver import ThreadingMixIn
from database_client import log_event

PORT = 7860
output_queue = []
output_lock = threading.Lock()
MAX_QUEUE_SIZE = 50
MAX_RETRIES = 3
BASE_DELAY = 0.5

logging.basicConfig(level=logging.INFO, format="%(asctime)s [health] %(message)s")
log = logging.getLogger("health")

# ── Threaded server ──────────────────────────────────────
class ThreadedHealthServer(ThreadingMixIn, HTTPServer):
    allow_reuse_address = True
    daemon_threads = True

# ── Retry helper ─────────────────────────────────────────
def _retry_request(method, url, **kwargs):
    timeout = kwargs.pop("timeout", 5)
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            import urllib.request
            req = urllib.request.Request(url, method=method, **kwargs)
            resp = urllib.request.urlopen(req, timeout=timeout)
            return resp
        except Exception as e:
            log.warning("retry %d/%d: %s", attempt, MAX_RETRIES, e)
            if attempt < MAX_RETRIES:
                delay = BASE_DELAY * (2 ** (attempt - 1)) + random.uniform(0, 0.5)
                time.sleep(min(delay, 4))
            else:
                return None

# ── Checks con cache local de 5s ─────────────────────────
_check_cache = {}
_CHECK_TTL = 5

def _cached_check(name, fn, ttl=_CHECK_TTL):
    now = time.time()
    cached = _check_cache.get(name)
    if cached and (now - cached["ts"]) < ttl:
        return cached["val"]
    val = fn()
    _check_cache[name] = {"val": val, "ts": now}
    return val

def check_openrouter():
    """Check OpenRouter reachable via proxy"""
    try:
        # Usar el proxy local (mas confiable que salida directa)
        import urllib.request
        resp = urllib.request.urlopen("http://localhost:8080/health", timeout=5)
        return resp.status == 200
    except Exception:
        return False

def check_proxy():
    import urllib.request
    for attempt in range(1, 6):
        try:
            resp = urllib.request.urlopen("http://localhost:8080/health", timeout=3)
            if resp.status == 200:
                return True
        except Exception:
            delay = 0.5 * (2 ** (attempt - 1)) + random.uniform(0, 0.3)
            time.sleep(min(delay, 2))
    return False

def check_internet():
    """Check general internet connectivity"""
    try:
        import urllib.request
        resp = urllib.request.urlopen("https://google.com", timeout=5)
        return resp.status == 200
    except Exception:
        try:
            resp = urllib.request.urlopen("https://1.1.1.1", timeout=5)
            return True
        except Exception:
            return False

def check_claude():
    try:
        r = subprocess.run(
            ["/home/agent/.local/bin/claude", "--version"],
            capture_output=True, text=True, timeout=5
        )
        return r.returncode == 0
    except Exception:
        return False

def check_hermes():
    """Check Hermes process running"""
    try:
        r = subprocess.run(
            ["pgrep", "-f", "hermes"],
            capture_output=True, text=True, timeout=5
        )
        return r.returncode == 0
    except Exception:
        return False

class HealthHandler(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        now = datetime.utcnow().isoformat() + "Z"
        cl = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(cl) if cl > 0 else b""

        if self.path == "/output":
            try:
                data = json.loads(body) if body else {}
                msg = {"timestamp": now, "agent": data.get("agent","unknown"),
                       "type": data.get("type","result"), "content": data.get("content",""),
                       "status": data.get("status","ok"), "task_id": data.get("task_id")}
                with output_lock:
                    output_queue.append(msg)
                    if len(output_queue) > MAX_QUEUE_SIZE:
                        output_queue.pop(0)
                self._json(200, {"status":"ok","queued":True})
            except Exception as e:
                self._json(400, {"status":"error","error":str(e)})

        elif self.path == "/task":
            try:
                data = json.loads(body) if body else {}
                task = {"id":data.get("id","task_"+now.replace(":","-")),
                        "agent":data.get("agent","hermes"),
                        "action":data.get("action","chat"),
                        "prompt":data.get("prompt",""), "timestamp":now}
                with output_lock:
                    output_queue.append({"type":"task_queued","task":task})
                self._json(200, {"status":"ok","task":task})
            except Exception as e:
                self._json(400, {"status":"error","error":str(e)})

        elif self.path.startswith("/hermes/chat"):
            try:
                data = json.loads(body) if body else {}
                prompt = data.get("prompt", "")
                if not prompt:
                    self._json(400, {"status":"error","error":"prompt required"})
                    return
                import shlex
                hermes_path = os.path.expanduser("~/.local/bin/hermes")
                if not os.path.exists(hermes_path):
                    hermes_path = "/home/agent/.local/bin/hermes"
                args = [hermes_path, "chat", "-z", prompt]
                log.info("Hermes chat: %s", prompt[:60])
                r = subprocess.run(
                    args,
                    capture_output=True, text=True, timeout=180
                )
                self._json(200, {
                    "status":"ok",
                    "response":r.stdout.strip() if r.stdout else r.stderr.strip(),
                    "returncode":r.returncode
                })
            except subprocess.TimeoutExpired:
                self._json(504, {"status":"error","error":"Hermes timeout 180s"})
            except Exception as e:
                self._json(500, {"status":"error","error":str(e)})
        elif self.path == "/memory":
            try:
                data = json.loads(body) if body else {}
                mp = "/app/shared-memory.json"
                if os.path.exists(mp):
                    with open(mp) as f:
                        mem = json.load(f)
                else:
                    mem = {"context":{},"tasks":[],"results":[],"log":[]}
                if "context" in data: mem["context"].update(data["context"])
                for k in ("task","result"):
                    if k in data: mem[f"{k}s"].append(data[k])
                if "log" in data:
                    data["log"]["timestamp"] = now
                    mem["log"].append(data["log"])
                    if len(mem["log"]) > 100: mem["log"] = mem["log"][-100:]
                with open(mp, "w") as f:
                    json.dump(mem, f, indent=2, ensure_ascii=False)
                self._json(200, {"status":"ok","updated":True})
            except Exception as e:
                self._json(400, {"status":"error","error":str(e)})
        else:
            self._json(404, {"error":"not found"})

    def do_GET(self):
        if self.path == "/health":
            or_ok = _cached_check("or", check_openrouter, 10)
            px_ok = _cached_check("proxy", check_proxy, 5)
            cl_ok = _cached_check("claude", check_claude, 30)
            he_ok = _cached_check("hermes", check_hermes, 30)
            all_ok = or_ok and px_ok and cl_ok and he_ok
            data = {
                "status":"ok" if all_ok else "degraded",
                "timestamp": datetime.utcnow().isoformat() + "Z",
                "checks":{
                    "openrouter":"ok" if or_ok else "fail",
                    "anthropic_proxy":"ok" if px_ok else "fail",
                    "claude_code":"ok" if cl_ok else "fail",
                    "hermes_agent":"ok" if he_ok else "fail",
                }
            }
            status = 200 if all_ok else 503
            self._json(status, data)

        elif self.path == "/debug":
            data = {
                "timestamp": datetime.utcnow().isoformat() + "Z",
                "env":{
                    "OPENROUTER_API_KEY_SET": bool(os.environ.get("OPENROUTER_API_KEY")),
                    "ANTHROPIC_BASE_URL": os.environ.get("ANTHROPIC_BASE_URL","not set"),
                    "ANTHROPIC_MODEL": os.environ.get("ANTHROPIC_MODEL","not set"),
                    "HERMES_HOME": os.environ.get("HERMES_HOME","not set"),
                    "TELEGRAM_BOT_TOKEN_SET": bool(os.environ.get("TELEGRAM_BOT_TOKEN")),
                    "PROXY_PORT": os.environ.get("PROXY_PORT","8080"),
                },
                "files":{
                    "hermes_config": os.path.exists("/app/hermes_config.yaml"),
                    "claude_settings": os.path.exists("/home/agent/.claude/settings.json"),
                    "entrypoint": os.path.exists("/app/entrypoint.sh"),
                    "anthropic_proxy": os.path.exists("/app/anthropic_proxy.py"),
                },
                "network":{
                    "openrouter_reachable": check_openrouter(),
                    "proxy_reachable": check_proxy(),
                    "internet_reachable": check_internet(),
                }
            }
            self._json(200, data)

        elif self.path.startswith("/test/hermes"):
            self._handle_test_hermes()

        elif self.path.startswith("/test/claude"):
            self._handle_test_claude()

        elif self.path == "/output":
            with output_lock:
                msgs = list(output_queue)
            self._json(200, {"status":"ok", "count":len(msgs), "messages":msgs})

        elif self.path.startswith("/output/clear"):
            with output_lock:
                output_queue.clear()
            self._json(200, {"status":"ok","cleared":True})

        elif self.path == "/memory":
            mp = "/app/shared-memory.json"
            try:
                if os.path.exists(mp):
                    with open(mp) as f: mem = json.load(f)
                else:
                    mem = {"context":{},"tasks":[],"results":[],"log":[]}
                self._json(200, mem)
            except Exception as e:
                self._json(500, {"error":str(e)})

        elif self.path.startswith("/hermes/chat"):
            self._handle_hermes_chat()

        elif self.path == "/logs":
            try:
                with open("/tmp/entrypoint.log") as f:
                    self.send_response(200)
                    self.send_header("Content-Type","text/plain; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(f.read().encode())
            except FileNotFoundError:
                self._json(404, {"error":"log not found"})
        else:
            self._json(404, {"error":"not found"})

    def _handle_test_hermes(self):
        import urllib.parse
        try:
            qs = urllib.parse.urlparse(self.path).query
            params = urllib.parse.parse_qs(qs)
            prompt = params.get("prompt", ["Say hello in one word"])[0]
            # Usar httpx (mas confiable que urllib)
            import httpx
            for attempt in range(1, MAX_RETRIES + 1):
                try:
                    r = httpx.post(
                        "https://openrouter.ai/api/v1/chat/completions",
                        json={
                            "model":"nvidia/nemotron-3-ultra-550b-a55b:free",
                            "max_tokens":30,
                            "messages":[{"role":"user","content":prompt}]
                        },
                        headers={"Authorization": f"Bearer {os.environ.get('OPENROUTER_API_KEY','')}"},
                        timeout=60
                    )
                    data = r.json()
                    content = data.get("choices",[{}])[0].get("message",{}).get("content","")
                    self._json(200, {"status":"ok","agent":"hermes","response":content})
                    return
                except Exception as e:
                    if attempt < MAX_RETRIES:
                        delay = BASE_DELAY * (2**(attempt-1)) + random.uniform(0,0.5)
                        log.warning("test/hermes retry %d: %s (delay=%.1fs)", attempt, e, delay)
                        time.sleep(min(delay, 4))
                    else:
                        self._json(500, {"status":"error","error":str(e)})
        except Exception as e:
            self._json(500, {"status":"error","error":str(e)})

    def _handle_test_claude(self):
        import urllib.parse
        import httpx
        try:
            qs = urllib.parse.urlparse(self.path).query
            params = urllib.parse.parse_qs(qs)
            prompt = params.get("prompt", ["Say hello in one word"])[0]
            for attempt in range(1, MAX_RETRIES + 1):
                try:
                    r = httpx.post(
                        "http://localhost:8080/v1/messages",
                        json={
                            "model":"nvidia/nemotron-3-ultra-550b-a55b:free",
                            "max_tokens":50,
                            "messages":[{"role":"user","content":prompt}]
                        },
                        headers={
                            "Authorization": f"Bearer {os.environ.get('OPENROUTER_API_KEY','test')}",
                            "anthropic-version":"2023-06-01"
                        },
                        timeout=60
                    )
                    data = r.json()
                    self._json(200, {"status":"ok","response":data})
                    return
                except Exception as e:
                    if attempt < MAX_RETRIES:
                        delay = BASE_DELAY * (2**(attempt-1)) + random.uniform(0,0.5)
                        log.warning("test/claude retry %d: %s (delay=%.1fs)", attempt, e, delay)
                        time.sleep(min(delay, 4))
                    else:
                        self._json(500, {"status":"error","error":str(e)})
        except Exception as e:
            self._json(500, {"status":"error","error":str(e)})

    def _handle_hermes_chat(self):
        """Hermes chat via local HTTP gateway"""
        import urllib.parse
        import urllib.request
        import json
        import subprocess
        try:
            qs = urllib.parse.urlparse(self.path).query
            params = urllib.parse.parse_qs(qs)
            prompt = params.get("prompt", [""])[0]
            if not prompt:
                self._json(400, {"status":"error","error":"prompt parameter required"})
                return
            log.info("Hermes chat via HTTP: %s", prompt[:60])
            # Try ports 8080 and 8090
            success = False
            response_text = ""
            for port in (8080, 8090):
                url = f"http://127.0.0.1:{port}/hermes/chat"
                data = json.dumps({"prompt": prompt}).encode("utf-8")
                req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
                try:
                    with urllib.request.urlopen(req, timeout=30) as resp:
                        if resp.status == 200:
                            response_text = resp.read().decode("utf-8").strip()
                            success = True
                            break
                except Exception as e:
                    log.warning("Hermes HTTP port %s failed: %s", port, e)
                    continue
            if success:
                # Assume plain text response; if JSON, extract
                try:
                    resp_json = json.loads(response_text)
                    if isinstance(resp_json, dict) and "response" in resp_json:
                        response_text = resp_json["response"]
                except Exception:
                    pass
                self._json(200, {"status":"ok","response":response_text})
            else:
                # Fallback to CLI
                log.info("Falling back to Hermes CLI")
                import shlex
                cmd = f"/home/agent/.local/bin/hermes chat -z {shlex.quote(prompt)}"
                r = subprocess.run(
                    ["su", "-", "agent", "-c", cmd],
                    capture_output=True, text=True, timeout=180
                )
                result = r.stdout.strip() or r.stderr.strip()
                self._json(200, {"status":"ok","response":result,"returncode":r.returncode, "fallback":"cli"})
        except subprocess.TimeoutExpired:
            self._json(504, {"status":"error","error":"Hermes timeout 180s"})
        except Exception as e:
            self._json(500, {"status":"error","error":str(e)})
    def _json(self, status, data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type","application/json")
        self.send_header("Access-Control-Allow-Origin","*")
        self.send_header("Cache-Control","no-cache")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass

if __name__ == "__main__":
    server = ThreadedHealthServer(("0.0.0.0", PORT), HealthHandler)
    log.info("Health server v2.1 on port %d (threaded, cached checks)", PORT)
    server.serve_forever()