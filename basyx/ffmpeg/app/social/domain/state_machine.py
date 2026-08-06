from __future__ import annotations

from app.social.domain.enums import JobStatus
from app.social.domain.errors import SocialTransitionError

ALLOWED_TRANSITIONS: dict[JobStatus, frozenset[JobStatus]] = {
    JobStatus.DRAFT: frozenset({JobStatus.SCHEDULED, JobStatus.QUEUED, JobStatus.CANCELLED}),
    JobStatus.SCHEDULED: frozenset({JobStatus.QUEUED, JobStatus.CANCELLED}),
    JobStatus.QUEUED: frozenset({JobStatus.PREPARING, JobStatus.CANCELLED}),
    JobStatus.PREPARING: frozenset({JobStatus.PROCESSING, JobStatus.UPLOADING, JobStatus.RETRYING, JobStatus.FAILED, JobStatus.CANCELLED}),
    JobStatus.PROCESSING: frozenset({JobStatus.UPLOADING, JobStatus.RETRYING, JobStatus.FAILED, JobStatus.CANCELLED}),
    JobStatus.UPLOADING: frozenset({JobStatus.PUBLISHING, JobStatus.RETRYING, JobStatus.FAILED, JobStatus.CANCELLED}),
    JobStatus.PUBLISHING: frozenset({JobStatus.PUBLISHED, JobStatus.RETRYING, JobStatus.FAILED, JobStatus.CANCELLED}),
    JobStatus.RETRYING: frozenset({JobStatus.PREPARING, JobStatus.PROCESSING, JobStatus.UPLOADING, JobStatus.PUBLISHING, JobStatus.FAILED, JobStatus.CANCELLED}),
    JobStatus.PUBLISHED: frozenset(),
    JobStatus.FAILED: frozenset(),
    JobStatus.CANCELLED: frozenset(),
}


def validate_transition(current: str | JobStatus, target: str | JobStatus) -> JobStatus:
    source = JobStatus(current)
    destination = JobStatus(target)
    if destination not in ALLOWED_TRANSITIONS[source]:
        raise SocialTransitionError(f"Cannot transition social job from {source} to {destination}.")
    return destination
