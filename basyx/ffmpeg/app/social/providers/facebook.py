from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import httpx

from app.core.config import Settings
from app.social.domain.capabilities import ProviderCapabilities
from app.social.domain.enums import ConnectionStrategy, Provider
from app.social.providers.meta_graph import MetaGraphClient, insight_values
from app.social.providers.oauth import OAuthFoundationAdapter


class FacebookProvider(OAuthFoundationAdapter):

    def __init__(
        self, settings: Settings, *, http_client: httpx.AsyncClient | None = None
    ) -> None:
        self.client_id = settings.resolved_meta_app_id
        self.authorization_endpoint = (
            f"https://www.facebook.com/{settings.meta_graph_api_version}/dialog/oauth"
        )
        self._graph = MetaGraphClient(settings, http_client=http_client)
        self.capabilities = ProviderCapabilities(
            provider=Provider.FACEBOOK, connection_strategy=ConnectionStrategy.OAUTH,
            implementation_status="registered",
            account_types=["facebook_page"],
            # The Graph endpoint and normalization are implemented, but these
            # are opt-in scopes. A standard connection is never escalated.
            analytics=True,
            analytics_required_scopes=["pages_read_engagement", "read_insights"],
        )

    async def close(self) -> None:
        await self._graph.close()

    async def get_metrics(
        self, token: dict[str, Any], external_id: str
    ) -> dict[str, Any]:
        """Read actual Page-post data using the official Graph API.

        The compact fields request avoids deprecated aggregate guessing. A
        missing field stays absent in the normalized response; zero is never
        inferred from an empty Meta response.
        """

        payload = await self._graph.get(
            external_id,
            _token_mapping(token),
            params={
                "fields": (
                    "created_time,"
                    "insights.metric(post_impressions,post_engaged_users,"
                    "post_clicks,post_video_views),"
                    "reactions.limit(0).summary(true),"
                    "comments.limit(0).summary(true),shares"
                )
            },
        )
        insight_payload = payload.get("insights")
        insights = insight_values(insight_payload) if isinstance(insight_payload, dict) else {}
        normalized: dict[str, Any] = {
            "status": "available",
            "raw_metrics": {
                "post_insights": insight_payload if isinstance(insight_payload, dict) else {},
                "reactions": payload.get("reactions"),
                "comments": payload.get("comments"),
                "shares": payload.get("shares"),
            },
        }
        _set_number(normalized, "impressions", insights.get("post_impressions"))
        _set_number(normalized, "views", insights.get("post_video_views"))
        _set_number(normalized, "engaged_users", insights.get("post_engaged_users"))
        _set_number(normalized, "clicks", insights.get("post_clicks"))
        _set_number(normalized, "likes", _summary_count(payload.get("reactions")))
        _set_number(normalized, "comments", _summary_count(payload.get("comments")))
        shares = payload.get("shares")
        if isinstance(shares, dict):
            _set_number(normalized, "shares", shares.get("count"))
        if isinstance(payload.get("created_time"), str):
            normalized["published_at"] = payload["created_time"]
        if not any(
            key in normalized
            for key in ("impressions", "views", "engaged_users", "clicks", "likes", "comments", "shares")
        ):
            return {
                "status": "unavailable",
                "reason": "META_METRICS_NOT_AVAILABLE",
                "raw_metrics": normalized["raw_metrics"],
            }
        return normalized


def _token_mapping(token: dict[str, Any]) -> Mapping[str, object]:
    return token


def _summary_count(value: object) -> int | float | None:
    if not isinstance(value, dict):
        return None
    summary = value.get("summary")
    if not isinstance(summary, dict):
        return None
    count = summary.get("total_count")
    return count if isinstance(count, (int, float)) and not isinstance(count, bool) else None


def _set_number(target: dict[str, Any], key: str, value: object) -> None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        target[key] = value
