"""
Laguna S 2.1 — reasoning terminal.

A gradio.Server app: the FastAPI layer exposes one streaming endpoint at
/chat (SSE through Gradio's queue) and serves a hand-rolled HTML/CSS/JS
terminal from "/". The frontend uses Gradio's JS client to call /chat, so
it picks up queuing, SSE streaming, and concurrency control for free.

Reasoning is preserved across turns: the frontend re-sends prior assistant
turns with their content, so Laguna S 2.1 continues the conversation.

Backend talks to Hugging Face's inference router
(https://router.huggingface.co/v1) using a provider-routed model id
(`poolside/Laguna-S-2.1:<provider>`). HF_TOKEN is set as a Space secret;
the X-HF-Bill-To header ensures the request is billed to the org.
"""

import json
import os
from typing import Iterator

from openai import OpenAI

from gradio import Server
from fastapi.responses import HTMLResponse

# ---------------------------------------------------------------------------
# Backend: OpenAI-compatible client pointed at HF inference router.
# ---------------------------------------------------------------------------
HF_TOKEN = os.environ.get("HF_TOKEN") or ""
INFERENCE_BASE_URL = os.environ.get(
    "INFERENCE_BASE_URL", "https://router.huggingface.co/v1"
)
# Provider-routed model id, e.g. "poolside/Laguna-S-2.1:featherless-ai".
MODEL = os.environ.get("MODEL", "poolside/Laguna-S-2.1:featherless-ai")

client = OpenAI(
    api_key=HF_TOKEN or "missing-key",
    base_url=INFERENCE_BASE_URL,
    default_headers={"X-HF-Bill-To": "huggingface"},
)

# ---------------------------------------------------------------------------
# ANSI palette for the terminal look. The Chatbot renders content verbatim
# (render_markdown=False), so we emit raw escape codes and style the container.
# ---------------------------------------------------------------------------
RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
ITALIC = "\033[3m"
GREEN = "\033[32m"
CYAN = "\033[36m"
YELLOW = "\033[33m"
RED = "\033[31m"
GREY = "\033[90m"
BOLD_GREEN = BOLD + GREEN


def _coerce_messages(messages):
    """Convert a JSON-decoded `messages` arg into the OpenAI list-of-dicts
    shape. The JS client sends messages as a JSON-encoded string; the Python
    api decorates parameter binding independently. Normalize here so the
    handler works for either."""
    if messages is None:
        return []
    if isinstance(messages, str):
        try:
            decoded = json.loads(messages)
            return decoded if isinstance(decoded, list) else []
        except Exception:
            return []
    if isinstance(messages, list):
        return messages
    return []


def _coerce_bool(value, default=True):
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        s = value.strip().lower()
        if s in ("false", "0", "no", "off", ""):
            return False if s != "" else default
        if s in ("true", "1", "yes", "on"):
            return True
    return bool(value) if value is not None else default


def _delta(payload: dict) -> dict:
    return {"event": "delta", "text": payload.get("text", "")}


# ---------------------------------------------------------------------------
# /chat endpoint. With gradio.Server, a generator-typed function streams via
# SSE. We yield per-token deltas as they arrive from the poolside API, then
# a final `done` event with the accumulated content so the frontend can
# persist it for the next turn.
# ---------------------------------------------------------------------------
app = Server()


@app.api()
def chat(messages: list, reasoning: bool = True) -> Iterator[dict]:
    """Streaming chat endpoint. Takes `messages` (list of role/content dicts)
    and an optional `reasoning` bool. Streams `{"event":"delta","text":...}`
    per token, then a final `done` event with the full assistant content."""
    messages = _coerce_messages(messages)
    reasoning = _coerce_bool(reasoning, default=True)

    last_user = next(
        (m for m in reversed(messages) if m.get("role") == "user"), None
    )
    user_text = (last_user or {}).get("content", "")

    yield _delta({
        "text": f"{GREY}$ {RESET}{GREEN}user{RESET} {DIM}»{RESET} {user_text.replace(chr(10), ' ').strip()}\n",
    })
    yield _delta({
        "text": (
            f"{CYAN}laguna{RESET}{GREY}@{RESET}{YELLOW}huggingface{RESET}"
            f"{GREY}:{RESET}{DIM}~{RESET} {GREY}{'thinking…' if reasoning else 'responding…'}{RESET}\n"
        ),
    })

    full_text_parts: list[str] = []
    in_answer = False

    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            stream=True,
        )

        for chunk in response:
            if not chunk.choices:
                continue
            choice = chunk.choices[0]
            delta = getattr(choice, "delta", None)
            if delta is None:
                continue
            piece = getattr(delta, "content", None)
            if piece is None:
                continue

            if not in_answer:
                # First content chunk — open the answer box.
                yield _delta({
                    "text": f"{BOLD_GREEN}┌─ laguna ──────────────────────────{RESET}\n",
                })
                in_answer = True

            full_text_parts.append(piece)
            yield _delta({"text": piece})
    except Exception as e:
        yield _delta({
            "text": f"\n{BOLD}{RED}error{RESET} {DIM}»{RESET} {e}\n",
        })

    if in_answer:
        yield _delta({
            "text": f"\n{BOLD_GREEN}└───────────────────────────────────{RESET}\n",
        })
    yield _delta({"text": f"{GREY}── done ──{RESET}\n"})

    yield {
        "event": "done",
        "text": "",
        "assistant": {
            "role": "assistant",
            "content": "".join(full_text_parts),
        },
    }


# ---------------------------------------------------------------------------
# "/" serves the hand-rolled HTML terminal. It uses Gradio's JS client
# from a CDN, connects to the same origin, and calls /chat with SSE.
# ---------------------------------------------------------------------------
@app.get("/", response_class=HTMLResponse)
async def homepage():
    html_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.html")
    with open(html_path, "r", encoding="utf-8") as f:
        return f.read()


@app.get("/healthz")
async def healthz():
    return {"ok": True, "model": MODEL}


if __name__ == "__main__":
    app.launch(show_error=True)