from __future__ import annotations

import json

from fastapi import Request

PUBLIC_GET_PATHS = frozenset(
    {"/", "/health", "/version", "/docs", "/docs/oauth2-redirect", "/openapi.json", "/redoc"}
)


class ScopePolicy:
    """Maps existing and future API route families to stable authorization scopes."""

    @staticmethod
    def is_public(request: Request) -> bool:
        path = request.url.path
        callback_segments = tuple(segment for segment in path.split("/") if segment)
        return request.method == "GET" and (
            path in PUBLIC_GET_PATHS
            # OAuth callbacks deliberately rely on a single-use, short-lived
            # state record instead of an API key that a provider cannot send.
            # Keep this exemption exact: no nested route may accidentally
            # inherit callback's public status.
            or callback_segments[:3] == ("v1", "social", "accounts")
            and len(callback_segments) == 5
            and callback_segments[-1] == "callback"
        )

    async def required_scope(self, request: Request) -> str | None:
        path = request.url.path
        method = request.method
        if path == "/v1/auth/context":
            return None
        if path.startswith("/v1/social"):
            return self._social_scope(path, method)
        if path.startswith("/mcp"):
            return await self._mcp_scope(request)
        if path.startswith("/v1/api-keys") or path.startswith("/v1/audit-logs"):
            return "admin"
        if path == "/v1/templates" or path == "/v1/templates/categories" or (
            path.startswith("/v1/templates/") and path != "/v1/templates/run"
        ):
            return "templates:read" if method == "GET" else "admin"
        if path == "/v1/templates/run":
            return "templates:run"
        if path.startswith("/v1/jobs"):
            if method == "GET":
                return "jobs:read"
            if method == "DELETE" or path.endswith("/cancel"):
                return "jobs:cancel"
            return "jobs:create"
        if path.startswith("/v1/assets"):
            if method == "GET":
                return "assets:read"
            if method == "DELETE":
                return "assets:delete"
            return "assets:write"
        if path.startswith("/v1/media/") and method == "GET":
            return "operations:read"
        if path.startswith(
            ("/v1/video", "/v1/audio", "/v1/image", "/v1/whisper", "/v1/ytdlp")
        ) or path == "/v1/probe":
            return "operations:execute"
        if method == "GET":
            return "system:read"
        return "admin"

    @staticmethod
    def _social_scope(path: str, method: str) -> str:
        if "/assets" in path:
            return "assets:read" if method == "GET" else "assets:write"
        if "/analytics" in path:
            return "social:analytics:read"
        if "/jobs" in path:
            return "social:posts:read"
        if "/accounts" in path:
            return "social:accounts:read" if method == "GET" else "social:accounts:write"
        if "/posts" in path:
            if method == "GET":
                return "social:posts:read"
            if path.endswith("/publish"):
                return "social:posts:publish"
            if path.endswith("/schedule"):
                return "social:schedules:write"
            if path.endswith("/cancel"):
                return "social:posts:write"
            return "social:posts:write"
        return "social:accounts:read"

    @staticmethod
    async def _mcp_scope(request: Request) -> str:
        if request.method != "POST":
            return "mcp:read"
        try:
            payload = json.loads(await request.body())
        except (json.JSONDecodeError, UnicodeDecodeError):
            return "mcp:read"
        messages = payload if isinstance(payload, list) else [payload]
        methods = {
            str(message.get("method", ""))
            for message in messages
            if isinstance(message, dict)
        }
        return "mcp:execute" if "tools/call" in methods else "mcp:read"

    @staticmethod
    def is_job(required_scope: str | None) -> bool:
        return required_scope in {
            "templates:run",
            "operations:execute",
            "jobs:create",
            "mcp:execute",
            "social:posts:publish",
        }

    @staticmethod
    def is_upload(request: Request, required_scope: str | None) -> bool:
        return request.method in {"POST", "PUT", "PATCH"} and required_scope in {
            "templates:run",
            "operations:execute",
            "jobs:create",
            "assets:write",
            "mcp:execute",
        }
