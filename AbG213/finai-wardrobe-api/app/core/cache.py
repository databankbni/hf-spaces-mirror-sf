"""Redis cache layer — optional; no-op when REDIS_URL unset."""
from __future__ import annotations

import json
import logging
from typing import Any

from app.config import settings

log = logging.getLogger(__name__)

_redis_client: Any | None = None


async def get_redis() -> Any | None:
    global _redis_client
    if not settings.redis_url:
        return None
    if _redis_client is not None:
        return _redis_client
    try:
        import redis.asyncio as aioredis

        _redis_client = aioredis.from_url(settings.redis_url, decode_responses=True)
        await _redis_client.ping()
        log.info("Redis connected")
        return _redis_client
    except Exception as exc:
        log.warning("Redis unavailable, caching disabled: %s", exc)
        return None


async def cache_get(key: str) -> Any | None:
    client = await get_redis()
    if not client:
        return None
    raw = await client.get(key)
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return raw


async def cache_set(key: str, value: Any, ttl_seconds: int = 300) -> None:
    client = await get_redis()
    if not client:
        return
    payload = json.dumps(value) if not isinstance(value, str) else value
    await client.set(key, payload, ex=ttl_seconds)
