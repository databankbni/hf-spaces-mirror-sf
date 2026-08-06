from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import httpx

from app.core.config import Settings
from app.social.domain.capabilities import ProviderCapabilities
from app.social.domain.enums import ConnectionStrategy, Provider
from app.social.providers.meta_graph import MetaGraphClient, insight_values
from app.social.providers.oauth import OAuthFoundationAdapter


class InstagramProvider(OAuthFoundationAdapter):

    def __init__(
        self, settings: Settings, *, http_client: httpx.AsyncClient | None = None
    ) -> None:
        self.client_id = settings.resolved_meta_app_id
        self.authorization_endpoint = (
            f"https://www.facebook.com/{settings.meta_graph_api_version}/dialog/oauth"
        )
        self._graph = MetaGraphClient(settings, http_client=http_client)
        self.capabilities = ProviderCapabilities(
            provider=Provider.INSTAGRAM, connection_strategy=ConnectionStrategy.OAUTH,
            implementation_status="registered",
            account_types=["instagram_professional_account"],
            analytics=True,
            analytics_required_scopes=["instagram_basic", "instagram_manage_insights"],
        )

    async def close(self) -> None:
        await self._graph.close()

    async def get_metrics(
        self, token: dict[str, Any], external_id: str
    ) -> dict[str, Any]:
        """Fetch Instagram professional-media insights by product type.

        Meta does not support one universal metrics set. Querying the media
        object first prevents an unsupported-metric request for albums and
        ensures Reels use their documented metric family.
        """

        media = await self._graph.get(
            external_id,
            _token_mapping(token),
            params={"fields": "media_product_type,media_type,timestamp,permalink"},
        )
        product_type = str(media.get("media_product_type", "")).upper()
        media_type = str(media.get("media_type", "")).upper()
        metrics = _metrics_for(product_type, media_type)
        if not metrics:
            return {
                "status": "unavailable",
                "reason": "INSTAGRAM_MEDIA_TYPE_ANALYTICS_UNAVAILABLE",
                "raw_metrics": {"media": media},
            }
        payload = await self._graph.get(
            f"{external_id}/insights",
            _token_mapping(token),
            params={"metric": ",".join(metrics)},
        )
        values = insight_values(payload)
        if not values:
            # Meta documents an empty data set for unavailable data. It is not
            # a numeric zero and must not be stored as one.
            return {
                "status": "unavailable",
                "reason": "META_METRICS_NOT_AVAILABLE",
                "raw_metrics": {"media": media, "insights": payload},
            }
        normalized: dict[str, Any] = {
            "status": "available",
            "raw_metrics": {"media": media, "insights": payload},
        }
        for key in ("views", "reach", "likes", "comments", "shares", "saved"):
            _set_number(normalized, key, values.get(key))
        if isinstance(media.get("timestamp"), str):
            normalized["published_at"] = media["timestamp"]
        if isinstance(media.get("permalink"), str):
            normalized["url"] = media["permalink"]
        return normalized


def _metrics_for(product_type: str, media_type: str) -> list[str]:
    if product_type == "REELS":
        return ["views", "reach", "likes", "comments", "shares", "saved"]
    if product_type == "FEED":
        # `views` is applicable only to playable feed video. Image posts use
        # the common engagement/reach metrics.
        metrics = ["reach", "likes", "comments", "shares", "saved"]
        if media_type == "VIDEO":
            metrics.insert(0, "views")
        return metrics
    # Meta documents no per-item insights for an album. Do not issue a request
    # that would either fail or tempt callers to fabricate an aggregate.
    return []


def _token_mapping(token: dict[str, Any]) -> Mapping[str, object]:
    return token


def _set_number(target: dict[str, Any], key: str, value: object) -> None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        target[key] = value
