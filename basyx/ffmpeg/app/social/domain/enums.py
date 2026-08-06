from __future__ import annotations

from app.core.enums import StrEnum


class Provider(StrEnum):
    YOUTUBE = "youtube"
    FACEBOOK = "facebook"
    INSTAGRAM = "instagram"
    TIKTOK = "tiktok"
    X = "x"
    LINKEDIN = "linkedin"
    TELEGRAM = "telegram"
    WHATSAPP = "whatsapp"


class ConnectionStrategy(StrEnum):
    OAUTH = "oauth"
    TOKEN_BOT = "token_bot"
    BUSINESS_API = "business_api"


class AccountStatus(StrEnum):
    PENDING = "pending"
    CONNECTED = "connected"
    REAUTH_REQUIRED = "reauth_required"
    DISCONNECTED = "disconnected"
    ERROR = "error"


class PostStatus(StrEnum):
    DRAFT = "draft"
    SCHEDULED = "scheduled"
    QUEUED = "queued"
    PREPARING = "preparing"
    PROCESSING = "processing"
    UPLOADING = "uploading"
    PUBLISHING = "publishing"
    PUBLISHED = "published"
    PARTIAL_SUCCESS = "partial_success"
    RETRYING = "retrying"
    FAILED = "failed"
    CANCELLED = "cancelled"


class JobStatus(StrEnum):
    DRAFT = "draft"
    SCHEDULED = "scheduled"
    QUEUED = "queued"
    PREPARING = "preparing"
    PROCESSING = "processing"
    UPLOADING = "uploading"
    PUBLISHING = "publishing"
    PUBLISHED = "published"
    RETRYING = "retrying"
    FAILED = "failed"
    CANCELLED = "cancelled"


class PublishMode(StrEnum):
    NOW = "now"
    SCHEDULE = "schedule"
    DRAFT = "draft"


TERMINAL_JOB_STATUSES = frozenset(
    {JobStatus.PUBLISHED, JobStatus.FAILED, JobStatus.CANCELLED}
)
