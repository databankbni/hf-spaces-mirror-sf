from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError

from app.social.database import SocialDatabase
from app.social.domain.errors import SocialJobNotFoundError
from app.social.domain.state_machine import validate_transition
from app.social.models import SocialJob, SocialJobAttempt
from app.social.oauth.encryption import TokenCipher


class JobRepository:
    def __init__(self, database: SocialDatabase, cipher: TokenCipher) -> None:
        self.database = database
        self.cipher = cipher

    async def list(
        self, workspace_id: str, *, offset: int = 0, limit: int = 100
    ) -> list[SocialJob]:
        async with self.database.session(workspace_id) as session:
            return list(
                (
                    await session.scalars(
                        select(SocialJob)
                        .where(SocialJob.workspace_id == workspace_id)
                        .order_by(SocialJob.created_at.desc())
                        .offset(offset)
                        .limit(limit)
                    )
                ).all()
            )

    async def get(self, workspace_id: str, job_id: str) -> SocialJob:
        async with self.database.session(workspace_id) as session:
            record = await session.scalar(
                select(SocialJob).where(
                    SocialJob.id == job_id, SocialJob.workspace_id == workspace_id
                )
            )
            if record is None:
                raise SocialJobNotFoundError("Social job was not found.")
            return record

    async def get_by_idempotency(
        self, workspace_id: str, idempotency_key: str
    ) -> SocialJob | None:
        async with self.database.session(workspace_id) as session:
            return await session.scalar(
                select(SocialJob).where(
                    SocialJob.workspace_id == workspace_id,
                    SocialJob.idempotency_key == idempotency_key,
                )
            )

    async def list_for_post(self, workspace_id: str, post_id: str) -> list[SocialJob]:
        async with self.database.session(workspace_id) as session:
            return list(
                (
                    await session.scalars(
                        select(SocialJob).where(
                            SocialJob.workspace_id == workspace_id,
                            SocialJob.social_post_id == post_id,
                        )
                    )
                ).all()
            )

    async def create_many(self, jobs: list[SocialJob]) -> list[SocialJob]:
        if not jobs:
            return []
        try:
            async with self.database.session(jobs[0].workspace_id) as session:
                session.add_all(jobs)
                await session.commit()
                for record in jobs:
                    await session.refresh(record)
                return jobs
        except IntegrityError:
            canonical: list[SocialJob] = []
            for job in jobs:
                if not job.idempotency_key:
                    raise
                record = await self.get_by_idempotency(
                    job.workspace_id, job.idempotency_key
                )
                if record is None:
                    raise
                canonical.append(record)
            return canonical

    async def transition(
        self,
        workspace_id: str,
        job_id: str,
        status: str,
        *,
        error_code: str | None = None,
        error_message: str | None = None,
        next_attempt_at: datetime | None = None,
    ) -> SocialJob:
        async with self.database.session(workspace_id) as session:
            record = await session.scalar(
                select(SocialJob).where(
                    SocialJob.id == job_id, SocialJob.workspace_id == workspace_id
                )
            )
            if record is None:
                raise SocialJobNotFoundError("Social job was not found.")
            destination = validate_transition(record.status, status)
            record.status = destination.value
            record.error_code = error_code
            record.error_message = error_message
            record.next_attempt_at = next_attempt_at
            now = datetime.now(timezone.utc)
            if destination.value == "preparing" and record.started_at is None:
                record.started_at = now
            if destination.value in {"published", "failed", "cancelled"}:
                record.completed_at = now
            await session.commit()
            return record

    async def set_provider_state(
        self, workspace_id: str, job_id: str, state: dict[str, object] | None
    ) -> None:
        async with self.database.session(workspace_id) as session:
            record = await session.scalar(
                select(SocialJob).where(
                    SocialJob.id == job_id, SocialJob.workspace_id == workspace_id
                )
            )
            if record is None:
                raise SocialJobNotFoundError("Social job was not found.")
            record.provider_state_encrypted = self.cipher.encrypt(state) if state else None
            await session.commit()

    async def get_provider_state(self, workspace_id: str, job_id: str) -> dict[str, object]:
        async with self.database.session(workspace_id) as session:
            record = await session.scalar(
                select(SocialJob).where(
                    SocialJob.id == job_id, SocialJob.workspace_id == workspace_id
                )
            )
            if record is None:
                raise SocialJobNotFoundError("Social job was not found.")
            value = record.provider_state_encrypted
        if not value:
            return {}
        decoded = self.cipher.decrypt(value)
        return decoded if isinstance(decoded, dict) else {}

    async def defer_reconciliation(
        self, workspace_id: str, job_id: str, *, next_attempt_at: datetime
    ) -> SocialJob:
        """Keep provider processing in PUBLISHING without counting a retry."""
        async with self.database.session(workspace_id) as session:
            record = await session.scalar(
                select(SocialJob).where(
                    SocialJob.id == job_id, SocialJob.workspace_id == workspace_id
                )
            )
            if record is None:
                raise SocialJobNotFoundError("Social job was not found.")
            if record.status != "publishing":
                raise SocialJobNotFoundError("Social job is not awaiting provider reconciliation.")
            record.next_attempt_at = next_attempt_at
            await session.commit()
            await session.refresh(record)
            return record

    async def heartbeat(self, workspace_id: str, job_id: str) -> None:
        """Renew the active worker lease during a long streaming upload."""
        async with self.database.session(workspace_id) as session:
            record = await session.scalar(
                select(SocialJob).where(
                    SocialJob.id == job_id, SocialJob.workspace_id == workspace_id
                )
            )
            if record is None:
                raise SocialJobNotFoundError("Social job was not found.")
            record.updated_at = datetime.now(timezone.utc)
            await session.commit()

    async def start_attempt(self, workspace_id: str, job_id: str) -> SocialJobAttempt:
        async with self.database.session(workspace_id) as session:
            record = await session.scalar(
                select(SocialJob).where(
                    SocialJob.id == job_id, SocialJob.workspace_id == workspace_id
                )
            )
            if record is None:
                raise SocialJobNotFoundError("Social job was not found.")
            record.attempt_count += 1
            attempt = SocialJobAttempt(
                social_job_id=job_id,
                attempt_number=record.attempt_count,
                status="started",
            )
            session.add(attempt)
            await session.commit()
            await session.refresh(attempt)
            return attempt

    async def complete_attempt(
        self,
        attempt_id: str,
        *,
        status: str,
        error_code: str | None = None,
        error_message: str | None = None,
        provider_request_id: str | None = None,
    ) -> None:
        async with self.database.session() as session:
            attempt = await session.get(SocialJobAttempt, attempt_id)
            if attempt:
                attempt.status = status
                attempt.error_code = error_code
                attempt.error_message = error_message
                attempt.provider_request_id = provider_request_id
                attempt.completed_at = datetime.now(timezone.utc)
                await session.commit()

    async def claim_due(
        self, *, limit: int = 50, stale_after_seconds: int = 900
    ) -> list[SocialJob]:
        now = datetime.now(timezone.utc)
        stale_before = now - timedelta(seconds=stale_after_seconds)
        async with self.database.session() as session:
            active_statuses = ["preparing", "processing", "uploading", "publishing"]
            statement = (
                select(SocialJob)
                .where(
                    or_(
                        and_(
                            SocialJob.status.in_(["queued", "retrying"]),
                            (
                                SocialJob.next_attempt_at.is_(None)
                                | (SocialJob.next_attempt_at <= now)
                            ),
                        ),
                        and_(
                            SocialJob.status == "publishing",
                            SocialJob.next_attempt_at.is_not(None),
                            SocialJob.next_attempt_at <= now,
                        ),
                        and_(
                            SocialJob.status.in_(active_statuses),
                            SocialJob.updated_at <= stale_before,
                        ),
                    )
                )
                .order_by(SocialJob.created_at)
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
            jobs = list((await session.scalars(statement)).all())
            claimed: list[SocialJob] = []
            for job in jobs:
                # A provider-side processing poll is not a failed attempt and
                # must remain in PUBLISHING. Clear its due timestamp while the
                # worker owns this reconciliation pass.
                if job.status == "publishing" and job.next_attempt_at and job.next_attempt_at <= now:
                    job.next_attempt_at = None
                    claimed.append(job)
                    continue
                if job.status in active_statuses:
                    if job.attempt_count >= job.max_attempts:
                        validate_transition(job.status, "failed")
                        job.status = "failed"
                        job.error_code = "SOCIAL_WORKER_LEASE_EXPIRED"
                        job.error_message = "The worker lease expired after the retry limit."
                        job.completed_at = now
                        continue
                    validate_transition(job.status, "retrying")
                    job.status = "retrying"
                    job.error_code = "SOCIAL_WORKER_LEASE_EXPIRED"
                    job.error_message = "The worker lease expired; retrying safely."
                    job.next_attempt_at = now
                validate_transition(job.status, "preparing")
                job.status = "preparing"
                if job.started_at is None:
                    job.started_at = now
                claimed.append(job)
            await session.commit()
            return claimed
