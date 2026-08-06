"""WSGI entrypoint for Render / gunicorn.

Adds backend/ to sys.path so the existing relative imports
(data_feed, playbooks, sizing, indicators) keep working, then
exposes the Flask `app` object as `wsgi:app`.
"""
import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "backend"))

from server import app  # noqa: E402

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8077))
    app.run(host="0.0.0.0", port=port)

