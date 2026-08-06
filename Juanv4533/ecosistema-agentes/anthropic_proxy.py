#!/usr/bin/env python3
"""
Anthropic-to-OpenRouter Proxy v2.1 — Optimizado
Bridge concurrente: recibe requests Anthropic API, forwardea a OpenRouter
con cache, reintentos exponenciales y ThreadingHTTPServer.
"""
import os, json, sys, time, random, hashlib, logging
from http.server import BaseHTTPRequestHandler
from socketserver import ThreadingMixIn
from http.server import HTTPServer
from collections import OrderedDict

try:
    import httpx
except ImportError:
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "httpx", "-q"])
    import httpx

import semantic_memory
# ── Config ──────────────────────────────────────────────────
LISTEN_PORT = int(os.environ.get("PROXY_PORT", "8080"))
OPENROUTER_KEY = "PLACEHOLDER_OPENROUTER_KEY"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL = os.environ.get("DEFAULT_MODEL", "nvidia/nemotron-3-ultra-550b-a55b:free")
CACHE_MAX_SIZE = 128
CACHE_TTL = 60  # segundos
MAX_RETRIES = 3
BASE_DELAY = 1.0
MAX_DELAY = 10.0

logging.basicConfig(level=logging.INFO, format="%(asctime)s [proxy] %(message)s")
log = logging.getLogger("proxy")

MODEL_MAP = {
    "claude-sonnet-4-6": "nvidia/nemotron-3-ultra-550b-a55b:free",
    "claude-opus-4-8": "nvidia/nemotron-3-ultra-550b-a55b:free",
    "claude-haiku-4-5": "nvidia/nemotron-3-ultra-550b-a55b:free",
    "openrouter/owl-alpha": "nvidia/nemotron-3-ultra-550b-a55b:free",
    "default": "nvidia/nemotron-3-ultra-550b-a55b:free",
}

# ── Cache LRU con TTL ──────────────────────────────────────
class LRUCache:
    def __init__(self, maxsize=CACHE_MAX_SIZE, ttl=CACHE_TTL):
        self.maxsize = maxsize
        self.ttl = ttl
        self._store = OrderedDict()
        self._timestamps = {}

    def _make_key(self, data):
        raw = json.dumps(data, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(raw.encode()).hexdigest()

    def get(self, data):
        key = self._make_key(data)
        if key in self._store:
            if time.time() - self._timestamps[key] < self.ttl:
                self._store.move_to_end(key)
                return self._store[key]
            else:
                del self._store[key]
                del self._timestamps[key]
        return None

    def put(self, data, response):
        key = self._make_key(data)
        self._store[key] = response
        self._timestamps[key] = time.time()
        while len(self._store) > self.maxsize:
            k, _ = self._store.popitem(last=False)
            del self._timestamps[k]

_cache = LRUCache()

# ── Retry con exponential backoff + jitter ─────────────────
def _retry_call(client, method, url, **kwargs):
    last_exc = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = client.request(method, url, **kwargs)
            if resp.status_code in (429, 502, 503, 504):
                raise httpx.HTTPStatusError(
                    f"HTTP {resp.status_code}", request=resp.request, response=resp
                )
            resp.raise_for_status()
            return resp
        except (httpx.HTTPStatusError, httpx.TimeoutException,
                httpx.ConnectError, httpx.RemoteProtocolError) as e:
            last_exc = e
            status = getattr(e, 'response', None) and e.response.status_code or 0
            if attempt < MAX_RETRIES:
                delay = min(BASE_DELAY * (2 ** (attempt - 1)) + random.uniform(0, 1), MAX_DELAY)
                log.warning("Retry %d/%d after %s (status=%s, delay=%.1fs)",
                            attempt, MAX_RETRIES, type(e).__name__, status, delay)
                time.sleep(delay)
            else:
                log.error("All %d retries exhausted: %s", MAX_RETRIES, e)
    raise last_exc

# ── ThreadingHTTPServer ────────────────────────────────────
class ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
    """Cada request en su propio thread — no bloquea el pool."""
    allow_reuse_address = True
    daemon_threads = True

class ProxyHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        start = time.time()
        if self.path == "/v1/messages":
            self._handle_messages()
        else:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b'{"error":"not found"}')
        elapsed = time.time() - start
        log.info("%s %s → %.0fms", self.command, self.path, elapsed * 1000)

    def _handle_messages(self):
        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length)
        try:
            req = json.loads(body)
        except json.JSONDecodeError:
            self._send_json(400, {"error": "invalid json"})
            return

        # Sincronizar modelo
        model = req.get("model", "default")
        openrouter_model = MODEL_MAP.get(model, MODEL_MAP["default"])

        # Construir payload optimizado
        messages = self._build_messages(req)
        system_prompt = self._extract_system(req)

        if system_prompt:
            messages.insert(0, {"role": "system", "content": system_prompt.strip()})

            # Augment with semantic code context
            try:
            # Get the latest user message for querying
            user_messages = [m for m in req.get("messages", []) if m.get("role") == "user"]
            query_text = ""
            if user_messages:
            last = user_messages[-1]
            content = last.get("content", "")
            if isinstance(content, str):
            query_text = content
            elif isinstance(content, list):
            # extract text parts
            texts = []
            for part in content:
            if isinstance(part, dict) and part.get("type") == "text":
            texts.append(part.get("text", ""))
            query_text = " ".join(texts)
            if query_text:
            # Import semantic memory locally (already imported at top)
            from semantic_memory import query_similar
            results = query_similar(query_text, top_k=3)
            if results:
            context_parts = []
            for r in results:
            context_parts.append(f"# From {r["path"]}:\n{r["content"]}")
            context_text = "\n\n---\n\n".join(context_parts)
            # Prepend as a system message
            messages.insert(0, {"role": "system", "content": f"Relevant code context:\n{context_text}"})
            except Exception as e:
            # Log but continue
            pass
        payload = {
            "model": openrouter_model,
            "messages": messages,
            "max_tokens": min(req.get("max_tokens", 4096), 16384),
            "stream": req.get("stream", False),
            "temperature": req.get("temperature", 0.7),
        }
        if "tools" in req:
            payload["tools"] = req["tools"]
        if "tool_choice" in req:
            payload["tool_choice"] = req["tool_choice"]

        # Cache check (solo requests no-stream no-tools)
        use_cache = not payload["stream"] and "tools" not in payload
        if use_cache:
            cached = _cache.get(payload)
            if cached:
                self._send_json(200, cached)
                log.info("Cache HIT for %s", openrouter_model)
                return

        headers = {
            "Authorization": f"Bearer {OPENROUTER_KEY}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://huggingface.co/spaces/Juanv4533/ecosistema-agentes",
            "X-Title": "HF Space Claude Code + Hermes",
        }

        try:
            with httpx.Client(timeout=180) as client:
                resp = _retry_call(client, "POST", OPENROUTER_URL,
                                   json=payload, headers=headers)
                data = resp.json()
        except Exception as e:
            self._send_json(503, {"error": {"type": "upstream_error",
                                            "message": str(e)}})
            return

        anthropic_resp = self._to_anthropic(data)

        if use_cache:
            _cache.put(payload, anthropic_resp)

        self._send_json(200, anthropic_resp)

    def _extract_system(self, req):
        if "system" not in req:
            return None
        if isinstance(req["system"], str):
            return req["system"]
        if isinstance(req["system"], list):
            for block in req["system"]:
                if isinstance(block, dict) and block.get("type") == "text":
                    return block.get("text", "")
        return None

    def _build_messages(self, req):
        msgs = []
        for msg in req.get("messages", []):
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if isinstance(content, str):
                text = content.strip()
            elif isinstance(content, list):
                texts = []
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "text":
                        texts.append(part.get("text", ""))
                text = " ".join(texts).strip()
            else:
                continue
            if text:
                msgs.append({"role": role, "content": text})
        return msgs

    def _to_anthropic(self, openai_data):
        choice = openai_data.get("choices", [{}])[0]
        message = choice.get("message", {})
        content = []
        if message.get("content"):
            content.append({"type": "text", "text": message["content"]})
        if message.get("tool_calls"):
            for tc in message["tool_calls"]:
                func = tc.get("function", {})
                try:
                    args = json.loads(func.get("arguments", "{}"))
                except json.JSONDecodeError:
                    args = {}
                content.append({
                    "type": "tool_use",
                    "id": tc.get("id", ""),
                    "name": func.get("name", ""),
                    "input": args,
                })
        usage = openai_data.get("usage", {})
        return {
            "id": f"msg_{openai_data.get('id', 'unknown')}",
            "type": "message", "role": "assistant",
            "model": openai_data.get("model", "unknown"),
            "content": content,
            "stop_reason": self._map_stop(choice.get("finish_reason")),
            "stop_sequence": None,
            "usage": {
                "input_tokens": usage.get("prompt_tokens", 0),
                "output_tokens": usage.get("completion_tokens", 0),
            },
        }

    def _map_stop(self, reason):
        return {"stop": "end_turn", "length": "max_tokens",
                "tool_calls": "tool_use"}.get(reason, "end_turn")

    def do_GET(self):
        if self.path in ("/health", "/health/liveliness", "/"):
            self._send_json(200, {"status": "ok", "service": "anthropic-proxy-v2"})
        else:
            self.send_response(404)
            self.end_headers()

    def _send_json(self, status, data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass  # logging propio en do_POST

if __name__ == "__main__":
    server = ThreadedHTTPServer(("0.0.0.0", LISTEN_PORT), ProxyHandler)
    log.info("Anthropic-to-OpenRouter proxy v2.1 on port %d (threaded, cached, retry)", LISTEN_PORT)
    server.serve_forever()