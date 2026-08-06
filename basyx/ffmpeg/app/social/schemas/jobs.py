from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.social.domain.enums import JobStatus, Provider
from app.social.security import public_provider_data


class SocialJobView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    social_post_id: str
    social_post_target_id: str | None = None
    provider: Provider | None = None
    status: JobStatus
    attempt_count: int
    max_attempts: int
    next_attempt_at: datetime | None = None
    error_code: str | None = None
    error_message: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    updated_at: datetime

    @classmethod
    def from_record(cls, record: object) -> "SocialJobView":
        data = {
            key: value
            for key, value in vars(record).items()
            if not key.startswith("_") and key != "payload_json"
        }
        data["payload"] = public_provider_data(getattr(record, "payload_json", {}))
        return cls.model_validate(data)
