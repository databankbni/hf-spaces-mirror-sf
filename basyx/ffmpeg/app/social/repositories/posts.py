from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.social.database import SocialDatabase
from app.social.domain.errors import SocialIdempotencyConflictError, SocialPostNotFoundError
from app.social.models import (
    MediaVariant,
    SocialCampaign,
    SocialPost,
    SocialPostTarget,
    SocialSchedule,
)


class PostRepository:
    def __init__(self, database: SocialDatabase) -> None:
        self.database = database

    async def assert_related_resources_owned(
        self,
        workspace_id: str,
        *,
        campaign_id: str | None,
        variant_id: str | None,
    ) -> None:
        async with self.database.session(workspace_id) as session:
            if campaign_id:
                campaign = await session.scalar(
                    select(SocialCampaign.id).where(
                        SocialCampaign.id == campaign_id,
                        SocialCampaign.workspace_id == workspace_id,
                    )
                )
                if campaign is None:
                    raise SocialPostNotFoundError("Social campaign was not found.")
            if variant_id:
                variant = await session.scalar(
                    select(MediaVariant.id).where(
                        MediaVariant.id == variant_id,
                        MediaVariant.workspace_id == workspace_id,
                    )
                )
                if variant is None:
                    raise SocialPostNotFoundError("Media variant was not found.")

    async def list(
        self, workspace_id: str, *, offset: int = 0, limit: int = 100
    ) -> list[tuple[SocialPost, list[SocialPostTarget]]]:
        async with self.database.session(workspace_id) as session:
            posts = list(
                (
                    await session.scalars(
                        select(SocialPost)
                        .where(SocialPost.workspace_id == workspace_id)
                        .order_by(SocialPost.created_at.desc())
                        .offset(offset)
                        .limit(limit)
                    )
                ).all()
            )
            if not posts:
                return []
            targets = list(
                (
                    await session.scalars(
                        select(SocialPostTarget).where(
                            SocialPostTarget.social_post_id.in_([post.id for post in posts])
                        )
                    )
                ).all()
            )
        by_post: dict[str, list[SocialPostTarget]] = {}
        for target in targets:
            by_post.setdefault(target.social_post_id, []).append(target)
        return [(post, by_post.get(post.id, [])) for post in posts]

    async def get(
        self, workspace_id: str, post_id: str
    ) -> tuple[SocialPost, list[SocialPostTarget]]:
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
                        .where(SocialPostTarget.social_post_id == post_id)
                        .order_by(SocialPostTarget.created_at)
                    )
                ).all()
            )
            return post, targets

    async def get_by_post_id_unscoped(
        self, post_id: str
    ) -> tuple[SocialPost, list[SocialPostTarget]]:
        """Worker-only lookup; API requests must always use the tenant-scoped get."""
        async with self.database.session() as session:
            post = await session.get(SocialPost, post_id)
            if post is None:
                raise SocialPostNotFoundError("Social post was not found.")
            targets = list(
                (
                    await session.scalars(
                        select(SocialPostTarget).where(
                            SocialPostTarget.social_post_id == post_id
                        )
                    )
                ).all()
            )
            return post, targets

    async def get_by_idempotency(
        self, workspace_id: str, idempotency_key: str
    ) -> tuple[SocialPost, list[SocialPostTarget]] | None:
        async with self.database.session(workspace_id) as session:
            post = await session.scalar(
                select(SocialPost).where(
                    SocialPost.workspace_id == workspace_id,
                    SocialPost.idempotency_key == idempotency_key,
                )
            )
        return await self.get(workspace_id, post.id) if post else None

    async def create(
        self, post: SocialPost, targets: list[SocialPostTarget]
    ) -> tuple[SocialPost, list[SocialPostTarget]]:
        try:
            async with self.database.session(post.workspace_id) as session:
                session.add(post)
                await session.flush()
                for target in targets:
                    target.social_post_id = post.id
                    session.add(target)
                await session.commit()
                await session.refresh(post)
                for target in targets:
                    await session.refresh(target)
                return post, targets
        except IntegrityError:
            if post.idempotency_key:
                existing = await self.get_by_idempotency(
                    post.workspace_id, post.idempotency_key
                )
                if existing and existing[0].request_fingerprint == post.request_fingerprint:
                    return existing
                raise SocialIdempotencyConflictError(
                    "The idempotency key was already used for a different request."
                )
            raise

    async def set_status(
        self, workspace_id: str, post_id: str, status: str
    ) -> tuple[SocialPost, list[SocialPostTarget]]:
        async with self.database.session(workspace_id) as session:
            post = await session.scalar(
                select(SocialPost).where(
                    SocialPost.id == post_id, SocialPost.workspace_id == workspace_id
                )
            )
            if post is None:
                raise SocialPostNotFoundError("Social post was not found.")
            post.status = status
            if status == "published":
                post.published_at = datetime.now(timezone.utc)
            await session.commit()
        return await self.get(workspace_id, post_id)

    async def set_target_status(
        self,
        workspace_id: str,
        target_id: str,
        status: str,
        *,
        error_code: str | None = None,
        error_message: str | None = None,
        external_post_id: str | None = None,
        external_url: str | None = None,
        provider_metadata: dict[str, object] | None = None,
    ) -> SocialPostTarget:
        async with self.database.session(workspace_id) as session:
            target = await session.scalar(
                select(SocialPostTarget)
                .join(SocialPost, SocialPost.id == SocialPostTarget.social_post_id)
                .where(
                    SocialPostTarget.id == target_id,
                    SocialPost.workspace_id == workspace_id,
                )
            )
            if target is None:
                raise SocialPostNotFoundError("Social post target was not found.")
            target.status = status
            target.error_code = error_code
            target.error_message = error_message
            target.external_post_id = external_post_id or target.external_post_id
            target.external_url = external_url or target.external_url
            if provider_metadata:
                target.platform_metadata = {
                    **target.platform_metadata,
                    "provider": {
                        **(
                            target.platform_metadata.get("provider", {})
                            if isinstance(target.platform_metadata.get("provider"), dict)
                            else {}
                        ),
                        **provider_metadata,
                    },
                }
            if status == "published":
                target.published_at = datetime.now(timezone.utc)
            await session.commit()
            return target

    async def delete(self, workspace_id: str, post_id: str) -> None:
        post, _ = await self.get(workspace_id, post_id)
        async with self.database.session(workspace_id) as session:
            attached = await session.merge(post)
            await session.delete(attached)
            await session.commit()

    async def upsert_schedule(
        self,
        workspace_id: str,
        post_id: str,
        *,
        scheduled_at: datetime,
        timezone_name: str,
    ) -> SocialSchedule:
        await self.get(workspace_id, post_id)
        try:
            return await self._write_schedule(
                workspace_id, post_id, scheduled_at, timezone_name
            )
        except IntegrityError:
            # Two clients can race to schedule the same post. The unique
            # constraint remains authoritative; the loser retries as an update.
            return await self._write_schedule(
                workspace_id, post_id, scheduled_at, timezone_name
            )

    async def _write_schedule(
        self,
        workspace_id: str,
        post_id: str,
        scheduled_at: datetime,
        timezone_name: str,
    ) -> SocialSchedule:
        async with self.database.session(workspace_id) as session:
            schedule = await session.scalar(
                select(SocialSchedule)
                .where(SocialSchedule.social_post_id == post_id)
                .with_for_update()
            )
            if schedule is None:
                schedule = SocialSchedule(
                    social_post_id=post_id,
                    scheduled_at=scheduled_at,
                    timezone=timezone_name,
                    status="scheduled",
                )
                session.add(schedule)
            else:
                schedule.scheduled_at = scheduled_at
                schedule.timezone = timezone_name
                schedule.status = "scheduled"
            post = await session.get(SocialPost, post_id)
            if post:
                post.status = "scheduled"
                post.publish_mode = "schedule"
            await session.commit()
            await session.refresh(schedule)
            return schedule

    async def cancel_schedule(self, workspace_id: str, post_id: str) -> None:
        await self.get(workspace_id, post_id)
        async with self.database.session(workspace_id) as session:
            schedule = await session.scalar(
                select(SocialSchedule).where(SocialSchedule.social_post_id == post_id)
            )
            if schedule:
                schedule.status = "cancelled"
            await session.commit()

    async def claim_due_schedules(self, *, limit: int = 100) -> list[SocialSchedule]:
        now = datetime.now(timezone.utc)
        async with self.database.session() as session:
            statement = (
                select(SocialSchedule)
                .where(
                    SocialSchedule.status == "scheduled",
                    SocialSchedule.scheduled_at <= now,
                )
                .order_by(SocialSchedule.scheduled_at)
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
            records = list((await session.scalars(statement)).all())
            for record in records:
                record.status = "queued"
            await session.commit()
            return records
