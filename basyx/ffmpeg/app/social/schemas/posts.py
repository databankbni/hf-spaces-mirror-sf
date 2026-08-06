from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.social.domain.enums import PostStatus, Provider, PublishMode
from app.social.schemas.linkedin import LinkedInPostMetadata, LinkedInPostType
from app.social.schemas.tiktok import TikTokPostMetadata
from app.social.schemas.youtube import YouTubePostMetadata
from app.social.schemas.x import XPostMetadata


class PlatformCaption(BaseModel):
    """Typed superset of provider-specific content; unknown fields fail closed."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=500)
    description: str | None = Field(default=None, max_length=10_000)
    text: str | None = Field(default=None, max_length=10_000)
    caption: str | None = Field(default=None, max_length=10_000)
    commentary: str | None = Field(default=None, max_length=10_000)
    tags: list[str] = Field(default_factory=list, max_length=100)
    hashtags: list[str] = Field(default_factory=list, max_length=100)


class SocialPostTargetCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    social_account_id: str = Field(min_length=1, max_length=120)
    caption: PlatformCaption = Field(default_factory=PlatformCaption)
    youtube: YouTubePostMetadata | None = None
    tiktok: TikTokPostMetadata | None = None
    x: XPostMetadata | None = None
    linkedin: LinkedInPostMetadata | None = None

    @model_validator(mode="after")
    def reject_caption_policy_overlap(self) -> "SocialPostTargetCreate":
        # A title/description may be kept in the generic caption for clients
        # that render a draft UI, but publishing policy and YouTube-specific
        # values live only in the typed `youtube` object.
        values = [
            value
            for value in (self.youtube, self.tiktok, self.x, self.linkedin)
            if value is not None
        ]
        if len(values) > 1:
            raise ValueError("a social target may contain metadata for only one provider")
        return self


class SocialPostCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    media_asset_id: str | None = Field(default=None, min_length=1, max_length=255)
    targets: list[SocialPostTargetCreate] = Field(min_length=1, max_length=20)
    publish_mode: PublishMode = PublishMode.DRAFT
    campaign_id: str | None = Field(default=None, max_length=120)
    source_variant_id: str | None = Field(default=None, max_length=120)
    metadata: dict[str, Any] = Field(default_factory=dict)
    scheduled_at: datetime | None = None
    timezone: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def validate_schedule(self) -> "SocialPostCreate":
        if self.publish_mode == PublishMode.SCHEDULE and (
            self.scheduled_at is None or not self.timezone
        ):
            raise ValueError("scheduled_at and timezone are required for scheduled posts")
        if self.publish_mode == PublishMode.SCHEDULE:
            assert self.scheduled_at is not None and self.timezone is not None
            if self.scheduled_at.tzinfo is None or self.scheduled_at.utcoffset() is None:
                raise ValueError("scheduled_at must include a UTC offset")
            try:
                ZoneInfo(self.timezone)
            except ZoneInfoNotFoundError as exc:
                raise ValueError("timezone must be a valid IANA timezone") from exc
            if self.scheduled_at.astimezone(timezone.utc) <= datetime.now(timezone.utc):
                raise ValueError("scheduled_at must be in the future")
        if self.publish_mode != PublishMode.SCHEDULE and (
            self.scheduled_at is not None or self.timezone is not None
        ):
            raise ValueError("scheduled_at and timezone are only valid for scheduled posts")
        account_ids = [target.social_account_id for target in self.targets]
        if len(account_ids) != len(set(account_ids)):
            raise ValueError("targets must not contain duplicate social accounts")
        if self.media_asset_id is None:
            for target in self.targets:
                if target.x is not None and target.x.text is not None:
                    continue
                if (
                    target.linkedin is not None
                    and target.linkedin.post_type
                    in {LinkedInPostType.TEXT, LinkedInPostType.LINK}
                ):
                    continue
                raise ValueError(
                    "A media asset is required for this social target"
                )
        return self


class SocialPostTargetView(BaseModel):
    id: str
    social_account_id: str
    provider: Provider
    status: PostStatus
    caption: dict[str, Any]
    platform_metadata: dict[str, Any]
    external_post_id: str | None = None
    external_url: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    published_at: datetime | None = None


class SocialPostView(BaseModel):
    id: str
    media_asset_id: str | None = None
    campaign_id: str | None = None
    source_variant_id: str | None = None
    status: PostStatus
    publish_mode: PublishMode
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    published_at: datetime | None = None
    targets: list[SocialPostTargetView] = Field(default_factory=list)
