from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select

from app.social.database import SocialDatabase
from app.social.domain.errors import SocialCapabilityUnsupportedError, SocialPostNotFoundError
from app.social.models import SocialPost, SocialPostMetric, SocialPostTarget
from app.social.providers.registry import ProviderRegistry
from app.social.repositories.accounts import AccountRepository
from app.social.security import public_provider_data
from app.social.services.oauth_service import OAuthService


class AnalyticsService:
    """Normalizes only metrics returned by an authorized provider API."""

    def __init__(
        self,
        database: SocialDatabase,
        accounts: AccountRepository,
        providers: ProviderRegistry,
        oauth: OAuthService,
    ) -> None:
        self.database = database
        self.accounts = accounts
        self.providers = providers
        self.oauth = oauth

    async def account(self, workspace_id: str, account_id: str) -> dict[str, object]:
        account = await self.accounts.get(workspace_id, account_id)
        adapter = self.providers.get(account.provider)
        # YouTube Analytics API needs additional authorization beyond the
        # upload scope. Do not request it implicitly or fabricate channel data.
        if account.provider == "youtube":
            return {
                "account_id": account_id,
                "metrics": [],
                "status": "unavailable",
                "reason": "YOUTUBE_CHANNEL_ANALYTICS_REQUIRES_EXPLICIT_ADDITIONAL_AUTHORIZATION",
            }
        if not adapter.capabilities.analytics:
            raise SocialCapabilityUnsupportedError(f"{account.provider} analytics are unavailable.")
        missing = await self._missing_analytics_scopes(workspace_id, account_id, adapter)
        if missing:
            return {
                "account_id": account_id,
                "metrics": [],
                "status": "unavailable",
                "reason": self._authorization_reason(account.provider),
                "required_scopes": missing,
            }
        # social_post_metrics is intentionally post-target scoped. This API
        # therefore reports account authorization readiness without inventing
        # a Page/profile aggregate that cannot be represented in that model.
        return {
            "account_id": account_id,
            "metrics": [],
            "status": "unavailable",
            "reason": "ACCOUNT_LEVEL_METRICS_NOT_MODELED",
        }

    async def post(self, workspace_id: str, post_id: str) -> dict[str, object]:
        async with self.database.session(workspace_id) as session:
            post = await session.scalar(
                select(SocialPost).where(
                    SocialPost.id == post_id, SocialPost.workspace_id == workspace_id
                )
            )
            if post is None:
                raise SocialPostNotFoundError("Social post was not found.")
            targets = list(
                (
                    await session.scalars(
                        select(SocialPostTarget)
                        .join(SocialPost, SocialPost.id == SocialPostTarget.social_post_id)
                        .where(
                            SocialPostTarget.social_post_id == post_id,
                            SocialPost.workspace_id == workspace_id,
                        )
                    )
                ).all()
            )
        persisted: list[SocialPostMetric] = []
        unavailable: list[dict[str, object]] = []
        for target in targets:
            if not target.external_post_id:
                unavailable.append({"provider": target.provider, "status": "unavailable", "reason": "EXTERNAL_POST_ID_MISSING"})
                continue
            account = await self.accounts.get(workspace_id, target.social_account_id)
            adapter = self.providers.get(target.provider)
            if not adapter.capabilities.analytics:
                unavailable.append({"provider": target.provider, "status": "unavailable", "reason": "CAPABILITY_UNSUPPORTED"})
                continue
            missing = await self._missing_analytics_scopes(workspace_id, account.id, adapter)
            if missing:
                unavailable.append(
                    {
                        "provider": target.provider,
                        "status": "unavailable",
                        "reason": self._authorization_reason(target.provider),
                        "required_scopes": missing,
                    }
                )
                continue
            analytics_external_id = self._analytics_external_id(target)
            if analytics_external_id is None:
                unavailable.append(
                    {
                        "provider": target.provider,
                        "status": "unavailable",
                        "reason": "TIKTOK_PUBLIC_VIDEO_ID_UNAVAILABLE",
                    }
                )
                continue
            metrics = await self.oauth.execute_with_reauth_retry(
                workspace_id=workspace_id,
                account_id=account.id,
                operation=lambda token: adapter.get_metrics(
                    {
                        **token,
                        # This is trusted non-secret context. It allows a
                        # shared adapter to choose the official member or
                        # organization endpoint without reading repositories
                        # or credentials outside OAuthService/TokenService.
                        "_mediarouter_account_type": account.account_type,
                        "_mediarouter_external_account_id": account.external_account_id,
                    },
                    analytics_external_id,
                ),
            )
            if metrics.get("status") != "available":
                unavailable.append(
                    {
                        "provider": target.provider,
                        "status": "unavailable",
                        "reason": str(metrics.get("reason") or "PROVIDER_UNAVAILABLE"),
                    }
                )
                continue
            record = SocialPostMetric(
                social_post_id=post.id,
                social_post_target_id=target.id,
                provider=target.provider,
                views=self._int(metrics.get("views")),
                impressions=self._int(metrics.get("impressions")),
                likes=self._int(metrics.get("likes")),
                comments=self._int(metrics.get("comments")),
                shares=self._int(metrics.get("shares")),
                engagement_rate=self._float(metrics.get("engagement_rate")),
                published_at=self._timestamp(metrics.get("published_at")),
                raw_metrics=public_provider_data(dict(metrics.get("raw_metrics") or {})),
            )
            async with self.database.session(workspace_id) as session:
                session.add(record)
                await session.commit()
                await session.refresh(record)
            persisted.append(record)
        return {
            "post_id": post_id,
            "metrics": [self._view(item) for item in persisted],
            "unavailable": unavailable,
        }

    async def _missing_analytics_scopes(
        self, workspace_id: str, account_id: str, adapter: object
    ) -> list[str]:
        """Require explicit scopes recorded by TokenService before Graph calls."""

        account = await self.accounts.get(workspace_id, account_id)
        required = set(adapter.analytics_scopes(account.account_type))
        if not required:
            return []
        # Scope metadata is non-secret but still crosses the TokenService
        # boundary so no consumer grows a parallel credential access path.
        granted = await self.oauth.accounts.tokens.granted_scopes(
            workspace_id, account_id
        )
        return sorted(required - granted)

    @staticmethod
    def _analytics_external_id(target: SocialPostTarget) -> str | None:
        if target.provider != "tiktok":
            return target.external_post_id
        provider = (
            target.platform_metadata.get("provider")
            if isinstance(target.platform_metadata, dict)
            else None
        )
        public_ids = provider.get("public_post_ids") if isinstance(provider, dict) else None
        if not isinstance(public_ids, list):
            return None
        return next(
            (
                str(value)
                for value in public_ids
                if isinstance(value, (str, int)) and not isinstance(value, bool) and str(value)
            ),
            None,
        )

    @staticmethod
    def _authorization_reason(provider: str) -> str:
        if provider in {"facebook", "instagram"}:
            return "META_ANALYTICS_ADDITIONAL_AUTHORIZATION_REQUIRED"
        return f"{provider.upper()}_ANALYTICS_ADDITIONAL_AUTHORIZATION_REQUIRED"

    @staticmethod
    def _int(value: Any) -> int | None:
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _float(value: Any) -> float | None:
        if isinstance(value, bool):
            return None
        try:
            result = float(value)
        except (TypeError, ValueError):
            return None
        return result if result >= 0 else None

    @staticmethod
    def _timestamp(value: Any) -> datetime | None:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            try:
                return datetime.fromtimestamp(value, tz=timezone.utc)
            except (OSError, OverflowError, ValueError):
                return None
        if not isinstance(value, str):
            return None
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None

    @staticmethod
    def _view(item: SocialPostMetric) -> dict[str, object]:
        return {
            "provider": item.provider,
            "views": item.views,
            "impressions": item.impressions,
            "likes": item.likes,
            "comments": item.comments,
            "shares": item.shares,
            "engagement_rate": item.engagement_rate,
            "published_at": item.published_at,
            "retrieved_at": item.retrieved_at,
            "raw_metrics": public_provider_data(item.raw_metrics),
        }
