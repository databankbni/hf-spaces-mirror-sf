from __future__ import annotations

import asyncio

from app.core.logger import get_logger
from app.social.domain.enums import PostStatus
from app.social.services.social_service import SocialService
from app.social.workers.publisher import SocialPublisher

logger = get_logger(__name__)


class SocialSchedulerWorker:
    def __init__(self, social: SocialService, interval_seconds: int) -> None:
        self.social = social
        self.interval_seconds = interval_seconds
        self.publisher = SocialPublisher(social)
        self._task: asyncio.Task[None] | None = None
        self._stop = asyncio.Event()

    async def start(self) -> None:
        if self._task is not None or not self.social.ready:
            return
        self._stop.clear()
        self._task = asyncio.create_task(self._run(), name="social-scheduler")

    async def stop(self) -> None:
        self._stop.set()
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def tick(self) -> None:
        if not self.social.ready:
            return
        due = await self.social.publishing.posts.claim_due_schedules()
        for schedule in due:
            post, _ = await self.social.publishing.posts.get_by_post_id_unscoped(
                schedule.social_post_id
            )
            try:
                await self.social.publishing.queue(
                    post.workspace_id,
                    post.id,
                    idempotency_key=f"schedule:{schedule.id}",
                )
            except Exception as exc:
                # A scheduled output can expire after it was selected. The
                # durable schedule was already claimed, so materialize a safe
                # terminal post/target error instead of silently losing it.
                latest, targets = await self.social.publishing.posts.get(
                    post.workspace_id, post.id
                )
                code = getattr(exc, "code", "SOCIAL_SCHEDULE_PUBLISH_FAILED")
                message = str(exc) if getattr(exc, "code", None) else "Scheduled publishing could not start."
                for target in targets:
                    await self.social.publishing.posts.set_target_status(
                        post.workspace_id,
                        target.id,
                        PostStatus.FAILED.value,
                        error_code=code,
                        error_message=message,
                    )
                await self.social.publishing.posts.set_status(
                    post.workspace_id, latest.id, PostStatus.FAILED.value
                )
                await self.social.audit.record(
                    workspace_id=post.workspace_id,
                    event_type="SOCIAL_POST_FAILED",
                    social_post_id=post.id,
                    metadata={"error_code": code},
                )
                logger.warning(
                    "scheduled social publish failed before queuing",
                    extra={"workspace_id": post.workspace_id, "social_post_id": post.id, "error_code": code},
                )
        await self.publisher.tick()

    async def _run(self) -> None:
        while not self._stop.is_set():
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("social scheduler tick failed")
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self.interval_seconds)
            except TimeoutError:
                pass
