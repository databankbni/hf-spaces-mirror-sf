from __future__ import annotations

import hashlib
import json
from datetime import timezone

from app.core.config import Settings
from app.social.domain.enums import AccountStatus, JobStatus, PostStatus, PublishMode
from app.social.domain.errors import (
    SocialAccountDisconnectedError,
    SocialCapabilityUnsupportedError,
    SocialIdempotencyConflictError,
    SocialPermissionDeniedError,
    SocialPublishFailedError,
)
from app.social.models import SocialJob, SocialPost, SocialPostTarget
from app.social.providers.registry import ProviderRegistry
from app.social.repositories.accounts import AccountRepository
from app.social.repositories.jobs import JobRepository
from app.social.repositories.posts import PostRepository
from app.social.schemas.jobs import SocialJobView
from app.social.schemas.accounts import SocialPublishOptionsView
from app.social.schemas.posts import SocialPostCreate, SocialPostTargetView, SocialPostView
from app.social.services.media_asset_service import SocialMediaAssetService
from app.social.services.oauth_service import OAuthService
from app.social.security import public_provider_data


def _fingerprint(payload: SocialPostCreate) -> str:
    encoded = json.dumps(
        payload.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


def post_view(post: SocialPost, targets: list[SocialPostTarget]) -> SocialPostView:
    return SocialPostView(
        id=post.id,
        media_asset_id=post.media_asset_id,
        campaign_id=post.campaign_id,
        source_variant_id=post.source_variant_id,
        status=post.status,
        publish_mode=post.publish_mode,
        metadata=public_provider_data(post.metadata_json),
        created_at=post.created_at,
        updated_at=post.updated_at,
        published_at=post.published_at,
        targets=[
            SocialPostTargetView(
                id=target.id,
                social_account_id=target.social_account_id,
                provider=target.provider,
                status=target.status,
                caption=public_provider_data(target.caption_json),
                platform_metadata=public_provider_data(target.platform_metadata),
                external_post_id=target.external_post_id,
                external_url=target.external_url,
                error_code=target.error_code,
                error_message=target.error_message,
                published_at=target.published_at,
            )
            for target in targets
        ],
    )


class PublishingService:
    def __init__(
        self,
        settings: Settings,
        posts: PostRepository,
        jobs: JobRepository,
        accounts: AccountRepository,
        providers: ProviderRegistry,
        media_assets: SocialMediaAssetService,
        oauth: OAuthService,
    ) -> None:
        self.settings = settings
        self.posts = posts
        self.jobs = jobs
        self.accounts = accounts
        self.providers = providers
        self.media_assets = media_assets
        self.oauth = oauth

    async def list(
        self, workspace_id: str, *, offset: int = 0, limit: int = 100
    ) -> list[SocialPostView]:
        return [
            post_view(post, targets)
            for post, targets in await self.posts.list(
                workspace_id, offset=offset, limit=limit
            )
        ]

    async def get(self, workspace_id: str, post_id: str) -> SocialPostView:
        return post_view(*(await self.posts.get(workspace_id, post_id)))

    async def create(
        self,
        *,
        workspace_id: str,
        user_id: str,
        payload: SocialPostCreate,
        idempotency_key: str | None,
    ) -> SocialPostView:
        fingerprint = _fingerprint(payload)
        if payload.publish_mode == PublishMode.NOW and not idempotency_key:
            raise SocialIdempotencyConflictError(
                "Idempotency-Key is required when publish_mode is now."
            )
        if idempotency_key:
            existing = await self.posts.get_by_idempotency(workspace_id, idempotency_key)
            if existing:
                if existing[0].request_fingerprint != fingerprint:
                    raise SocialIdempotencyConflictError(
                        "The idempotency key was already used for a different request."
                    )
                return post_view(*existing)

        account_records = []
        await self.posts.assert_related_resources_owned(
            workspace_id,
            campaign_id=payload.campaign_id,
            variant_id=payload.source_variant_id,
        )
        for target in payload.targets:
            account = await self.accounts.get(workspace_id, target.social_account_id)
            if account.status != AccountStatus.CONNECTED.value:
                raise SocialAccountDisconnectedError(
                    f"The {account.provider} account is not connected."
                )
            self.providers.get(account.provider)
            if account.provider == "youtube" and target.youtube is None:
                raise SocialPublishFailedError(
                    "Typed YouTube metadata is required for a YouTube post."
                )
            if account.provider != "youtube" and target.youtube is not None:
                raise SocialPublishFailedError(
                    "YouTube metadata may only be used with a YouTube account."
                )
            if account.provider == "tiktok" and target.tiktok is None:
                raise SocialPublishFailedError(
                    "Typed TikTok metadata is required for a TikTok post."
                )
            if account.provider != "tiktok" and target.tiktok is not None:
                raise SocialPublishFailedError(
                    "TikTok metadata may only be used with a TikTok account."
                )
            if account.provider == "x" and target.x is None:
                raise SocialPublishFailedError(
                    "Typed X metadata is required for an X post."
                )
            if account.provider != "x" and target.x is not None:
                raise SocialPublishFailedError(
                    "X metadata may only be used with an X account."
                )
            if account.provider == "linkedin" and target.linkedin is None:
                raise SocialPublishFailedError(
                    "Typed LinkedIn metadata is required for a LinkedIn post."
                )
            if account.provider != "linkedin" and target.linkedin is not None:
                raise SocialPublishFailedError(
                    "LinkedIn metadata may only be used with a LinkedIn account."
                )
            if account.provider == "linkedin" and account.account_type not in {
                "linkedin_member",
                "linkedin_organization",
            }:
                raise SocialCapabilityUnsupportedError(
                    "This LinkedIn account type is not publishable."
                )
            if account.provider == "x" and payload.media_asset_id is None:
                if target.x is None or target.x.text is None:
                    raise SocialPublishFailedError(
                        "A text-only X post requires non-empty text."
                    )
            if account.provider == "linkedin" and target.linkedin is not None:
                post_type = target.linkedin.post_type.value
                if post_type in {"image", "video"} and payload.media_asset_id is None:
                    raise SocialPublishFailedError(
                        f"A LinkedIn {post_type} post requires a media asset."
                    )
                if post_type == "text" and payload.media_asset_id is not None:
                    raise SocialPublishFailedError(
                        "LinkedIn text posts must not include an unused media asset."
                    )
            account_records.append(account)
        if payload.publish_mode in {PublishMode.NOW, PublishMode.SCHEDULE}:
            for account in account_records:
                await self._assert_publish_authorized(workspace_id, account)

        initial = {
            PublishMode.DRAFT: PostStatus.DRAFT,
            PublishMode.NOW: PostStatus.DRAFT,
            PublishMode.SCHEDULE: PostStatus.DRAFT,
        }[payload.publish_mode]
        post = SocialPost(
            workspace_id=workspace_id,
            campaign_id=payload.campaign_id,
            media_asset_id=payload.media_asset_id,
            source_variant_id=payload.source_variant_id,
            status=initial.value,
            publish_mode=payload.publish_mode.value,
            idempotency_key=idempotency_key,
            request_fingerprint=fingerprint,
            metadata_json=payload.metadata,
            created_by=user_id,
        )
        targets = [
            SocialPostTarget(
                social_post_id="",
                social_account_id=target.social_account_id,
                provider=account.provider,
                status=PostStatus.DRAFT.value,
                caption_json=target.caption.model_dump(exclude_none=True),
                platform_metadata=(
                    {"youtube": target.youtube.model_dump(mode="json")}
                    if target.youtube is not None
                    else {"tiktok": target.tiktok.model_dump(mode="json")}
                    if target.tiktok is not None
                    else {"x": target.x.model_dump(mode="json")}
                    if target.x is not None
                    else {"linkedin": target.linkedin.model_dump(mode="json")}
                    if target.linkedin is not None
                    else {}
                ),
            )
            for target, account in zip(payload.targets, account_records, strict=True)
        ]
        created = await self.posts.create(post, targets)
        post, targets = created
        if payload.publish_mode == PublishMode.SCHEDULE:
            assert payload.scheduled_at is not None and payload.timezone is not None
            if post.media_asset_id is not None:
                await self.media_assets.assert_owned_and_readable(
                    workspace_id, post.media_asset_id
                )
            await self.posts.upsert_schedule(
                workspace_id,
                post.id,
                scheduled_at=payload.scheduled_at.astimezone(timezone.utc),
                timezone_name=payload.timezone,
            )
            return await self.get(workspace_id, post.id)
        if payload.publish_mode == PublishMode.NOW:
            assert idempotency_key is not None
            await self.queue(workspace_id, post.id, idempotency_key=idempotency_key)
            return await self.get(workspace_id, post.id)
        return post_view(*created)

    async def queue(
        self, workspace_id: str, post_id: str, *, idempotency_key: str
    ) -> list[SocialJobView]:
        post, targets = await self.posts.get(workspace_id, post_id)
        if post.media_asset_id is not None:
            await self.media_assets.assert_owned_and_readable(
                workspace_id, post.media_asset_id
            )
        jobs: list[SocialJob] = []
        candidates: list[SocialJob] = []
        for target in targets:
            account = await self.accounts.get(workspace_id, target.social_account_id)
            if account.status != AccountStatus.CONNECTED.value:
                raise SocialAccountDisconnectedError(
                    f"The {account.provider} account is not connected."
                )
            await self._assert_publish_authorized(workspace_id, account)
            key = f"{idempotency_key}:{target.id}"
            existing = await self.jobs.get_by_idempotency(workspace_id, key)
            if existing:
                jobs.append(existing)
                continue
            candidate = SocialJob(
                workspace_id=workspace_id,
                social_post_id=post.id,
                social_post_target_id=target.id,
                provider=target.provider,
                status=JobStatus.QUEUED.value,
                max_attempts=self.settings.social_publish_retry_limit,
                idempotency_key=key,
                payload_json={"media_asset_id": post.media_asset_id},
            )
            candidates.append(candidate)
        if candidates:
            jobs.extend(await self.jobs.create_many(candidates))
        await self.posts.set_status(workspace_id, post_id, PostStatus.QUEUED.value)
        for target in targets:
            if target.status == PostStatus.DRAFT.value:
                await self.posts.set_target_status(
                    workspace_id, target.id, PostStatus.QUEUED.value
                )
        return [SocialJobView.from_record(job) for job in jobs]

    async def validate_post_targets(self, workspace_id: str, post_id: str) -> None:
        _, targets = await self.posts.get(workspace_id, post_id)
        for target in targets:
            account = await self.accounts.get(workspace_id, target.social_account_id)
            if account.status != AccountStatus.CONNECTED.value:
                raise SocialAccountDisconnectedError(
                    f"The {account.provider} account is not connected."
                )
            await self._assert_publish_authorized(workspace_id, account)

    async def publish_options(
        self, workspace_id: str, account_id: str
    ) -> SocialPublishOptionsView:
        account = await self.accounts.get(workspace_id, account_id)
        await self._assert_publish_authorized(workspace_id, account)
        adapter = self.providers.get(account.provider)
        options = await self.oauth.execute_with_reauth_retry(
            workspace_id=workspace_id,
            account_id=account.id,
            operation=adapter.get_publish_options,
        )
        return SocialPublishOptionsView(
            account_id=account.id,
            provider=account.provider,
            options=public_provider_data(options),
        )

    async def _assert_publish_authorized(
        self, workspace_id: str, account: object
    ) -> None:
        provider = str(getattr(account, "provider"))
        adapter = self.providers.get(provider)
        capabilities = adapter.capabilities
        if not capabilities.publish_supported:
            raise SocialCapabilityUnsupportedError(
                f"{provider} publishing is unavailable for this application."
            )
        account_type = str(getattr(account, "account_type", ""))
        metadata = getattr(account, "metadata_json", {})
        adapter.validate_publish_account(
            account_type,
            metadata if isinstance(metadata, dict) else {},
        )
        required = set(
            adapter.publishing_scopes(account_type)
        )
        if not required:
            return
        granted = await self.oauth.accounts.tokens.granted_scopes(
            workspace_id, str(getattr(account, "id"))
        )
        missing = sorted(required - granted)
        if missing:
            raise SocialPermissionDeniedError(
                f"Reconnect the {provider} account and explicitly authorize publishing."
            )

    async def cancel(self, workspace_id: str, post_id: str) -> SocialPostView:
        _, targets = await self.posts.get(workspace_id, post_id)
        for job in await self.jobs.list_for_post(workspace_id, post_id):
            if job.status not in {"published", "failed", "cancelled"}:
                await self.jobs.transition(workspace_id, job.id, JobStatus.CANCELLED.value)
        for target in targets:
            if target.status not in {"published", "failed", "cancelled"}:
                await self.posts.set_target_status(
                    workspace_id, target.id, PostStatus.CANCELLED.value
                )
        await self.posts.cancel_schedule(workspace_id, post_id)
        await self.posts.set_status(workspace_id, post_id, PostStatus.CANCELLED.value)
        return await self.get(workspace_id, post_id)

    async def reconcile(self, workspace_id: str, post_id: str) -> SocialPostView:
        post, targets = await self.posts.get(workspace_id, post_id)
        states = {target.status for target in targets}
        if states == {PostStatus.PUBLISHED.value}:
            status = PostStatus.PUBLISHED
        elif PostStatus.PUBLISHED.value in states and states <= {
            PostStatus.PUBLISHED.value,
            PostStatus.FAILED.value,
        }:
            status = PostStatus.PARTIAL_SUCCESS
        elif states == {PostStatus.FAILED.value}:
            status = PostStatus.FAILED
        else:
            return post_view(post, targets)
        return post_view(*(await self.posts.set_status(workspace_id, post_id, status.value)))

    async def delete(self, workspace_id: str, post_id: str) -> None:
        post = await self.get(workspace_id, post_id)
        # Deleting a persisted external video must delete it at the provider
        # first. The tenant-scoped post/target lookup prevents cross-workspace
        # deletion and the provider token belongs to the target account.
        for target in post.targets:
            if not target.external_post_id:
                continue
            adapter = self.providers.get(target.provider)
            if not adapter.capabilities.delete_post:
                raise SocialCapabilityUnsupportedError(
                    f"{target.provider} does not support deleting published posts."
                )
            await self.oauth.execute_with_reauth_retry(
                workspace_id=workspace_id,
                account_id=target.social_account_id,
                operation=lambda token: adapter.delete_post(token, target.external_post_id),
            )
        await self.posts.delete(workspace_id, post_id)
