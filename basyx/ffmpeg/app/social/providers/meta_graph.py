"""Official Meta Graph API helpers shared by Meta analytics adapters.

Access tokens are sent as Authorization bearer credentials instead of URL
parameters. This prevents accidental credential capture by URL logging,
proxies, exceptions, or observability tooling.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import httpx

from app.core.config import Settings
from app.social.domain.errors import (
    SocialPermissionDeniedError,
    SocialProviderUnavailableError,
    SocialRateLimitedError,
    SocialReauthRequiredError,
)

_GRAPH_API_ROOT = "https://graph.facebook.com"
_AUTHENTICATION_ERROR_CODES = frozenset({102, 190})
_PERMISSION_ERROR_CODES = frozenset({10, 200, 299})
_RATE_LIMIT_ERROR_CODES = frozenset({4, 17, 32, 613})


class MetaGraphClient:
    """Minimal Graph transport with normalized, non-sensitive errors."""

    def __init__(
        self, settings: Settings, *, http_client: httpx.AsyncClient | None = None
    ) -> None:
        self._version = settings.meta_graph_api_version
        self._client = http_client or httpx.AsyncClient(
            timeout=httpx.Timeout(30.0), follow_redirects=False
        )
        self._owns_client = http_client is None

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def get(
        self, object_path: str, token: Mapping[str, object], *, params: Mapping[str, str]
    ) -> dict[str, Any]:
        access_token = token.get("access_token")
        if not isinstance(access_token, str) or not access_token:
            raise SocialReauthRequiredError("The Meta account requires reauthorization.")
        try:
            response = await self._client.get(
                f"{_GRAPH_API_ROOT}/{self._version}/{object_path.lstrip('/')}",
                params=dict(params),
                headers={"Authorization": f"Bearer {access_token}"},
            )
        except httpx.TransportError as exc:
            raise SocialProviderUnavailableError(
                "Meta analytics is temporarily unavailable."
            ) from exc
        if response.is_success:
            try:
                payload = response.json()
            except ValueError as exc:
                raise SocialProviderUnavailableError(
                    "Meta returned an invalid analytics response."
                ) from exc
            if isinstance(payload, dict):
                return payload
            raise SocialProviderUnavailableError("Meta returned an invalid analytics response.")
        self._raise_graph_error(response)
        raise AssertionError("Meta graph error mapping must raise")

    @staticmethod
    def _raise_graph_error(response: httpx.Response) -> None:
        code: int | None = None
        try:
            payload = response.json()
            error = payload.get("error", {}) if isinstance(payload, dict) else {}
            raw_code = error.get("code") if isinstance(error, dict) else None
            code = int(raw_code) if raw_code is not None else None
        except (TypeError, ValueError):
            pass
        if response.status_code == 401 or code in _AUTHENTICATION_ERROR_CODES:
            raise SocialReauthRequiredError("The Meta account requires reauthorization.")
        if response.status_code == 403 or code in _PERMISSION_ERROR_CODES:
            raise SocialPermissionDeniedError("Meta analytics permission was denied.")
        if response.status_code == 429 or code in _RATE_LIMIT_ERROR_CODES:
            raise SocialRateLimitedError("Meta analytics rate limit reached.")
        if response.status_code >= 500 or code == 1:
            raise SocialProviderUnavailableError("Meta analytics is temporarily unavailable.")
        raise SocialProviderUnavailableError("Meta analytics request was rejected.")


def insight_values(payload: Mapping[str, Any]) -> dict[str, int | float | None]:
    """Extract only scalar values Meta actually returned for each metric."""

    metrics: dict[str, int | float | None] = {}
    raw_data = payload.get("data")
    if not isinstance(raw_data, list):
        return metrics
    for item in raw_data:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str):
            continue
        value: Any = None
        values = item.get("values")
        if isinstance(values, list) and values and isinstance(values[-1], dict):
            value = values[-1].get("value")
        elif isinstance(item.get("total_value"), dict):
            value = item["total_value"].get("value")
        if isinstance(value, bool):
            continue
        if isinstance(value, (int, float)):
            metrics[item["name"]] = value
    return metrics
