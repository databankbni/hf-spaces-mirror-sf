from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

from app.core.exceptions import MediaAPIError
from app.core.logger import get_logger
from app.social.domain.enums import JobStatus, PostStatus
from app.social.domain.errors import SocialPublishFailedError
from app.social.domain.retry import classify_retry
from app.social.models import SocialJob, SocialPost, SocialPostTarget
from app.social.schemas.linkedin import LinkedInPostMetadata
from app.social.schemas.tiktok import TikTokPostMetadata
from app.social.schemas.youtube import YouTubePostMetadata
from app.social.schemas.x import XPostMetadata
from app.social.services.social_service import SocialService

logger = get_logger(__name__)


class SocialPublisher:
    """Durable provider worker; HTTP handlers only enqueue a SocialJob."""

    def __init__(self, social: SocialService) -> None:
        self.social = social

    async def tick(self) -> None:
        if not self.social.ready:
            return
        for job in await self.social.jobs.repository.claim_due(
            stale_after_seconds=self.social.settings.social_job_stale_after_seconds
        ):
            await self.process(job.workspace_id, job.id)

    async def process(self, workspace_id: str, job_id: str) -> None:
        jobs = self.social.jobs.repository
        job = await jobs.get(workspace_id, job_id)
        if job.status == JobStatus.PUBLISHING.value:
            # A completed upload may remain server-side processing for minutes.
            # Polling is not a retry and never increments attempt_count.
            await self._reconcile_external(workspace_id, job, attempt_id=None)
            return
        if job.status in {JobStatus.RETRYING.value, JobStatus.QUEUED.value}:
            job = await jobs.transition(workspace_id, job.id, JobStatus.PREPARING.value)
        elif job.status != JobStatus.PREPARING.value:
            return
        attempt = await jobs.start_attempt(workspace_id, job.id)
        job = await jobs.get(workspace_id, job.id)
        try:
            post, target, account, adapter = await self._context(workspace_id, job)
            await self.social.publishing.posts.set_target_status(
                workspace_id, target.id, PostStatus.PREPARING.value
            )
            job = await jobs.transition(workspace_id, job.id, JobStatus.PROCESSING.value)

            # An external ID means the provider accepted a previous upload.
            # Reconcile it instead of creating a duplicate after a crash.
            if target.external_post_id:
                # Upload recovery data is no longer needed after the external
                # identity is durable, and bearer-like upload URLs should not
                # be retained beyond that point.
                await jobs.set_provider_state(workspace_id, job.id, None)
                job = await jobs.transition(workspace_id, job.id, JobStatus.UPLOADING.value)
                job = await jobs.transition(workspace_id, job.id, JobStatus.PUBLISHING.value)
                await self._reconcile_external(workspace_id, job, attempt_id=attempt.id)
                return

            media = (
                await self.social.media_assets.resolve_for_publish(
                    workspace_id,
                    post.media_asset_id,
                    source_variant_id=post.source_variant_id,
                )
                if post.media_asset_id is not None
                else {}
            )
            linkedin_data = target.platform_metadata.get("linkedin")
            if target.provider == "linkedin" and not isinstance(
                linkedin_data, dict
            ):
                raise SocialPublishFailedError(
                    "Typed LinkedIn metadata is missing from this target."
                )
            linkedin_post = (
                LinkedInPostMetadata.model_validate(linkedin_data)
                if target.provider == "linkedin" and linkedin_data
                else None
            )
            media["linkedin_post_metadata"] = (
                linkedin_post.model_dump(mode="json")
                if linkedin_post is not None
                else None
            )
            media["provider_account_id"] = str(account.external_account_id)
            media["provider_account_type"] = str(account.account_type)
            await adapter.validate_media(media)
            job = await jobs.transition(workspace_id, job.id, JobStatus.UPLOADING.value)
            await self.social.publishing.posts.set_target_status(
                workspace_id, target.id, PostStatus.UPLOADING.value
            )
            youtube_data = target.platform_metadata.get("youtube")
            if target.provider == "youtube" and not isinstance(youtube_data, dict):
                raise SocialPublishFailedError(
                    "Typed YouTube metadata is missing from this target."
                )
            youtube = (
                YouTubePostMetadata.model_validate(youtube_data)
                if target.provider == "youtube" and youtube_data
                else None
            )
            tiktok_data = target.platform_metadata.get("tiktok")
            if target.provider == "tiktok" and not isinstance(tiktok_data, dict):
                raise SocialPublishFailedError(
                    "Typed TikTok metadata is missing from this target."
                )
            tiktok = (
                TikTokPostMetadata.model_validate(tiktok_data)
                if target.provider == "tiktok" and tiktok_data
                else None
            )
            x_data = target.platform_metadata.get("x")
            if target.provider == "x" and not isinstance(x_data, dict):
                raise SocialPublishFailedError(
                    "Typed X metadata is missing from this target."
                )
            x_post = (
                XPostMetadata.model_validate(x_data)
                if target.provider == "x" and x_data
                else None
            )
            state = await jobs.get_provider_state(workspace_id, job.id)

            async def persist_upload_session(value: str | None) -> None:
                # Resumable session URLs are bearer-like. JobRepository encrypts
                # them and SocialJobView intentionally never exposes the field.
                await jobs.set_provider_state(
                    workspace_id,
                    job.id,
                    {"youtube_upload_session_url": value} if value else None,
                )

            async def persist_provider_state(
                value: dict[str, object] | None,
            ) -> None:
                # Provider upload sessions and publish recovery state remain
                # encrypted in SocialJob.provider_state_encrypted.
                await jobs.set_provider_state(workspace_id, job.id, value)

            media["youtube_resource"] = youtube.to_youtube_resource() if youtube else None
            media["notify_subscribers"] = youtube.notify_subscribers if youtube else True
            media["upload_session_url"] = state.get("youtube_upload_session_url")
            media["persist_upload_session"] = persist_upload_session
            media["tiktok_post_info"] = (
                tiktok.to_post_info() if tiktok is not None else None
            )
            media["x_post_metadata"] = (
                x_post.model_dump(mode="json") if x_post is not None else None
            )
            media["provider_account_id"] = str(account.external_account_id)
            media["provider_account_type"] = str(account.account_type)
            media["provider_state"] = state
            media["persist_provider_state"] = persist_provider_state
            media["heartbeat"] = lambda: jobs.heartbeat(workspace_id, job.id)
            uploaded = await self.social.oauth.execute_with_reauth_retry(
                workspace_id=workspace_id,
                account_id=account.id,
                operation=lambda request_token: adapter.upload_media(request_token, media),
            )
            identity_type = str(uploaded.get("identity_type") or "post")
            if identity_type not in {"post", "media", "none"}:
                raise SocialPublishFailedError(
                    f"{target.provider} returned an invalid upload identity type."
                )
            upload_id = uploaded.get("id")
            if identity_type in {"post", "media"} and (
                not isinstance(upload_id, str) or not upload_id
            ):
                raise SocialPublishFailedError(
                    f"{target.provider} upload did not return a durable external ID."
                )
            # YouTube and TikTok insertion/upload initialization already
            # produce the durable provider post identity. X media uploads do
            # not: their media ID remains encrypted recovery state until
            # POST /2/tweets returns the actual post ID.
            await self.social.publishing.posts.set_target_status(
                workspace_id,
                target.id,
                PostStatus.UPLOADING.value,
                external_post_id=(str(upload_id) if identity_type == "post" else None),
                external_url=str(uploaded.get("url")) if uploaded.get("url") else None,
                provider_metadata={
                    "upload_completed": True,
                    "upload_identity_type": identity_type,
                    **(
                        uploaded.get("metadata", {})
                        if isinstance(uploaded.get("metadata"), dict)
                        else {}
                    ),
                },
            )
            if identity_type == "post":
                await jobs.set_provider_state(workspace_id, job.id, None)
            job = await jobs.transition(workspace_id, job.id, JobStatus.PUBLISHING.value)
            await self.social.publishing.posts.set_target_status(
                workspace_id, target.id, PostStatus.PUBLISHING.value
            )
            await self.social.audit.record(
                workspace_id=workspace_id,
                event_type="SOCIAL_POST_PUBLISH_STARTED",
                provider=target.provider,
                social_account_id=account.id,
                social_post_id=post.id,
                social_job_id=job.id,
            )
            publish_state = await jobs.get_provider_state(workspace_id, job.id)
            publish_payload = {
                "upload": uploaded,
                "provider_state": publish_state,
                "persist_provider_state": persist_provider_state,
                "provider_account_id": str(account.external_account_id),
                "x_post_metadata": (
                    x_post.model_dump(mode="json") if x_post is not None else None
                ),
                "linkedin_post_metadata": (
                    linkedin_post.model_dump(mode="json")
                    if linkedin_post is not None
                    else None
                ),
                "provider_account_type": str(account.account_type),
                "idempotency_key": job.idempotency_key,
            }
            recovered = await self.social.oauth.execute_with_reauth_retry(
                workspace_id=workspace_id,
                account_id=account.id,
                operation=lambda request_token: adapter.reconcile_pending_publish(
                    request_token, publish_payload
                ),
            )
            published = recovered
            if published is None:
                published = await self.social.oauth.execute_with_reauth_retry(
                    workspace_id=workspace_id,
                    account_id=account.id,
                    operation=lambda request_token: adapter.publish(
                        request_token, publish_payload
                    ),
                )
            external_id = published.get("id") if isinstance(published, dict) else None
            if not isinstance(external_id, str) or not external_id:
                raise SocialPublishFailedError(
                    f"{target.provider} publishing did not return a durable post ID."
                )
            await self.social.publishing.posts.set_target_status(
                workspace_id,
                target.id,
                PostStatus.PUBLISHING.value,
                external_post_id=external_id,
                external_url=(
                    str(published.get("url")) if published.get("url") else None
                ),
                provider_metadata=(
                    published.get("metadata", {})
                    if isinstance(published.get("metadata"), dict)
                    else {}
                ),
            )
            await jobs.set_provider_state(workspace_id, job.id, None)
            await self._reconcile_external(workspace_id, job, attempt_id=attempt.id)
        except Exception as exc:
            await self._handle_failure(workspace_id, job, attempt.id, exc)
        finally:
            await self.social.publishing.reconcile(workspace_id, job.social_post_id)

    async def _context(
        self, workspace_id: str, job: SocialJob
    ) -> tuple[SocialPost, SocialPostTarget, object, object]:
        post, targets = await self.social.publishing.posts.get(workspace_id, job.social_post_id)
        target = next(item for item in targets if item.id == job.social_post_target_id)
        account = await self.social.accounts.repository.get(workspace_id, target.social_account_id)
        adapter = self.social.accounts.providers.get(account.provider)
        return post, target, account, adapter

    async def _reconcile_external(
        self, workspace_id: str, job: SocialJob, *, attempt_id: str | None
    ) -> None:
        try:
            post, target, account, adapter = await self._context(workspace_id, job)
            if not target.external_post_id:
                raise SocialPublishFailedError(
                    "The provider upload has no durable external ID to reconcile."
                )
            result = await self.social.oauth.execute_with_reauth_retry(
                workspace_id=workspace_id,
                account_id=account.id,
                operation=lambda request_token: adapter.get_publish_status(
                    request_token, target.external_post_id
                ),
            )
            normalized = result.get("status")
            metadata = result.get("metadata") if isinstance(result.get("metadata"), dict) else {}
            if normalized == "published":
                await self.social.publishing.posts.set_target_status(
                    workspace_id,
                    target.id,
                    PostStatus.PUBLISHED.value,
                    external_post_id=str(result.get("id") or target.external_post_id),
                    external_url=str(result.get("url")) if result.get("url") else None,
                    provider_metadata=metadata,
                )
                await self.social.jobs.repository.transition(
                    workspace_id, job.id, JobStatus.PUBLISHED.value
                )
                if attempt_id:
                    await self.social.jobs.repository.complete_attempt(
                        attempt_id,
                        status="published",
                        provider_request_id=str(result.get("id") or target.external_post_id),
                    )
                await self.social.audit.record(
                    workspace_id=workspace_id,
                    event_type="SOCIAL_POST_PUBLISHED",
                    provider=target.provider,
                    social_account_id=account.id,
                    social_post_id=post.id,
                    social_job_id=job.id,
                    metadata={"external_post_id": target.external_post_id},
                )
                logger.info(
                    "social_publish_completed",
                    extra={
                        "workspace_id": workspace_id,
                        "provider": target.provider,
                        "social_account_id": account.id,
                        "social_post_id": post.id,
                        "target_id": target.id,
                        "job_id": job.id,
                        "external_post_id": target.external_post_id,
                    },
                )
                return
            if normalized == "processing":
                await self.social.publishing.posts.set_target_status(
                    workspace_id, target.id, PostStatus.PROCESSING.value, provider_metadata=metadata
                )
                await self.social.jobs.repository.defer_reconciliation(
                    workspace_id,
                    job.id,
                    next_attempt_at=datetime.now(timezone.utc)
                    + timedelta(
                        seconds=max(
                            5,
                            int(
                                getattr(
                                    adapter,
                                    "reconciliation_poll_seconds",
                                    30,
                                )
                            ),
                        )
                    ),
                )
                if attempt_id:
                    await self.social.jobs.repository.complete_attempt(
                        attempt_id, status="processing", provider_request_id=target.external_post_id
                    )
                return
            if normalized in {"failed", "deleted", "unavailable"}:
                # The shared lifecycle has no provider-specific DELETED or
                # UNAVAILABLE terminal states. Preserve the normalized result
                # in safe provider metadata before RetryService maps it onto
                # RETRYING/FAILED, so status reconciliation remains auditable.
                await self.social.publishing.posts.set_target_status(
                    workspace_id,
                    target.id,
                    PostStatus.FAILED.value,
                    external_post_id=target.external_post_id,
                    provider_metadata={
                        **metadata,
                        "normalized_status": normalized,
                    },
                )
            raise adapter.publish_failure(result)
        except Exception as exc:
            await self._handle_failure(workspace_id, job, attempt_id, exc)
        finally:
            await self.social.publishing.reconcile(workspace_id, job.social_post_id)

    async def _handle_failure(
        self, workspace_id: str, job: SocialJob, attempt_id: str | None, exc: Exception
    ) -> None:
        jobs = self.social.jobs.repository
        status_code = exc.status_code if isinstance(exc, MediaAPIError) else None
        decision = classify_retry(
            status_code=status_code,
            network_error=not isinstance(exc, MediaAPIError),
            attempt=max(job.attempt_count, 1),
        )
        code = getattr(exc, "code", "SOCIAL_PUBLISH_FAILED")
        safe_message = (
            str(exc)
            if isinstance(exc, MediaAPIError)
            else "A temporary provider error occurred."
        )
        if attempt_id:
            await jobs.complete_attempt(
                attempt_id, status="failed", error_code=code, error_message=safe_message
            )
        refresh_succeeded = True
        if decision.refresh_token_first:
            account_id: str | None = None
            try:
                _, targets = await self.social.publishing.posts.get(
                    workspace_id, job.social_post_id
                )
                target = next(
                    item for item in targets if item.id == job.social_post_target_id
                )
                account_id = target.social_account_id
                await self.social.oauth.refresh(workspace_id=workspace_id, account_id=account_id)
            except Exception:
                refresh_succeeded = False
                if account_id:
                    await self.social.accounts.repository.set_status(
                        workspace_id, account_id, "reauth_required"
                    )
        can_retry = (
            decision.retryable
            and refresh_succeeded
            and job.attempt_count < job.max_attempts
        )
        if can_retry:
            jitter = random.uniform(0, max(1, decision.delay_seconds * 0.2))
            next_attempt = datetime.now(timezone.utc) + timedelta(
                seconds=decision.delay_seconds + jitter
            )
            await jobs.transition(
                workspace_id,
                job.id,
                JobStatus.RETRYING.value,
                error_code=code,
                error_message=safe_message,
                next_attempt_at=next_attempt,
            )
            if job.social_post_target_id:
                await self.social.publishing.posts.set_target_status(
                    workspace_id,
                    job.social_post_target_id,
                    PostStatus.RETRYING.value,
                    error_code=code,
                    error_message=safe_message,
                )
            return
        await jobs.transition(
            workspace_id,
            job.id,
            JobStatus.FAILED.value,
            error_code=code,
            error_message=safe_message,
        )
        if job.social_post_target_id:
            await self.social.publishing.posts.set_target_status(
                workspace_id,
                job.social_post_target_id,
                PostStatus.FAILED.value,
                error_code=code,
                error_message=safe_message,
            )
        await self.social.audit.record(
            workspace_id=workspace_id,
            event_type="SOCIAL_POST_FAILED",
            provider=job.provider,
            social_post_id=job.social_post_id,
            social_job_id=job.id,
            metadata={"error_code": code},
        )
        logger.warning(
            "social publish failed",
            extra={
                "workspace_id": workspace_id,
                "provider": job.provider,
                "social_post_id": job.social_post_id,
                "job_id": job.id,
                "retry_count": job.attempt_count,
                "error_code": code,
            },
        )
