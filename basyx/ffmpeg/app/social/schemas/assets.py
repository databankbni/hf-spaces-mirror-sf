from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.social.security import public_provider_data


class SocialMediaAssetRegister(BaseModel):
    """Reference a finished MediaRouter `/v1/media` output for publishing."""

    model_config = ConfigDict(extra="forbid")

    request_id: UUID
    filename: str = Field(min_length=1, max_length=255)


class SocialMediaAssetView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    request_id: str
    filename: str
    mime_type: str
    file_size: int
    metadata: dict[str, Any]
    created_at: datetime

    @classmethod
    def from_record(cls, record: object) -> "SocialMediaAssetView":
        return cls.model_validate(
            {
                "id": getattr(record, "id"),
                "request_id": getattr(record, "request_id"),
                "filename": getattr(record, "filename"),
                "mime_type": getattr(record, "mime_type"),
                "file_size": getattr(record, "file_size"),
                "metadata": public_provider_data(getattr(record, "metadata_json", {})),
                "created_at": getattr(record, "created_at"),
            }
        )
