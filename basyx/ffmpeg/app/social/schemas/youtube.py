from __future__ import annotations

from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.enums import StrEnum


class YouTubePrivacyStatus(StrEnum):
    PRIVATE = "private"
    UNLISTED = "unlisted"
    PUBLIC = "public"


class YouTubeCategoryId(StrEnum):
    FILM_AND_ANIMATION = "1"
    AUTOS_AND_VEHICLES = "2"
    MUSIC = "10"
    PETS_AND_ANIMALS = "15"
    SPORTS = "17"
    TRAVEL_AND_EVENTS = "19"
    GAMING = "20"
    PEOPLE_AND_BLOGS = "22"
    COMEDY = "23"
    ENTERTAINMENT = "24"
    NEWS_AND_POLITICS = "25"
    HOWTO_AND_STYLE = "26"
    EDUCATION = "27"
    SCIENCE_AND_TECHNOLOGY = "28"
    NONPROFITS_AND_ACTIVISM = "29"


class YouTubePostMetadata(BaseModel):
    """The deliberately small, policy-aware YouTube upload contract.

    Google accepts many snippet/status fields.  Exposing only the fields
    MediaRouter implements prevents clients from smuggling arbitrary provider
    payloads into a durable publication job.
    """

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=5_000)
    tags: list[str] = Field(default_factory=list, max_length=500)
    category_id: YouTubeCategoryId | None = None
    privacy_status: YouTubePrivacyStatus = YouTubePrivacyStatus.PRIVATE
    made_for_kids: bool
    notify_subscribers: bool = True
    scheduled_publish_at: datetime | None = None

    @field_validator("tags")
    @classmethod
    def normalize_tags(cls, value: list[str]) -> list[str]:
        normalized = [tag.strip() for tag in value]
        if any(not tag for tag in normalized):
            raise ValueError("YouTube tags must not be blank")
        if any(len(tag) > 500 for tag in normalized):
            raise ValueError("A YouTube tag may not exceed 500 characters")
        if sum(len(tag) for tag in normalized) + max(0, len(normalized) - 1) > 500:
            raise ValueError("YouTube tags may not exceed 500 characters in total")
        return normalized

    @model_validator(mode="after")
    def validate_scheduled_publish(self) -> "YouTubePostMetadata":
        if self.scheduled_publish_at is None:
            return self
        if self.privacy_status is not YouTubePrivacyStatus.PRIVATE:
            raise ValueError("YouTube scheduled_publish_at requires privacy_status=private")
        if self.scheduled_publish_at.tzinfo is None or self.scheduled_publish_at.utcoffset() is None:
            raise ValueError("YouTube scheduled_publish_at must include a UTC offset")
        if self.scheduled_publish_at.astimezone(timezone.utc) <= datetime.now(timezone.utc):
            raise ValueError("YouTube scheduled_publish_at must be in the future")
        return self

    def to_youtube_resource(self) -> dict[str, object]:
        status: dict[str, object] = {
            "privacyStatus": self.privacy_status.value,
            "selfDeclaredMadeForKids": self.made_for_kids,
        }
        if self.scheduled_publish_at is not None:
            status["publishAt"] = self.scheduled_publish_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        snippet: dict[str, object] = {
            "title": self.title,
            "description": self.description,
            "tags": self.tags,
        }
        if self.category_id is not None:
            snippet["categoryId"] = self.category_id.value
        return {"snippet": snippet, "status": status}
