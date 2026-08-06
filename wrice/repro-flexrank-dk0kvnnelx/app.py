from __future__ import annotations

import html
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


APP_DIR = Path(__file__).resolve().parent
BUNDLE_PATH = APP_DIR / "evidence" / "bundle.json"
SUMMARY_PATH = APP_DIR / "pages" / "00-summary.md"


def load_text(path: Path) -> str:
    if not path.exists():
        return f"{path.name} not found."
    return path.read_text(encoding="utf-8")


def render_index() -> bytes:
    bundle = json.loads(load_text(BUNDLE_PATH))
    summary = load_text(SUMMARY_PATH)
    body = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>FlexRank Reproduction</title>
  <style>
    body {{ font-family: system-ui, sans-serif; margin: 2rem; max-width: 960px; }}
    pre {{ background: #f6f8fa; padding: 1rem; overflow-x: auto; }}
  </style>
</head>
<body>
  <h1>FlexRank Reproduction</h1>
  <p>Paper ID: <code>DK0kvnNelx</code>. Attempt ID: <code>{html.escape(bundle["attempt_id"])}</code>.</p>
  <h2>Summary</h2>
  <pre>{html.escape(summary)}</pre>
  <h2>Evidence Bundle</h2>
  <pre>{html.escape(json.dumps(bundle, indent=2))}</pre>
</body>
</html>
"""
    return body.encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == "/evidence/bundle.json":
            payload = load_text(BUNDLE_PATH).encode("utf-8")
            content_type = "application/json; charset=utf-8"
        else:
            payload = render_index()
            content_type = "text/html; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 7860), Handler).serve_forever()
