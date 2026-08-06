from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.enums import StrEnum


class TikTokPrivacyLevel(StrEnum):
    PUBLIC_TO_EVERYONE = "PUBLIC_TO_EVERYONE"
    MUTUAL_FOLLOW_FRIENDS = "MUTUAL_FOLLOW_FRIENDS"
    FOLLOWER_OF_CREATOR = "FOLLOWER_OF_CREATOR"
    SELF_ONLY = "SELF_ONLY"


class TikTokPostMetadata(BaseModel):
    """Typed Direct Post declarations required by TikTok's current API."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(default="", max_length=2200)
    privacy_level: TikTokPrivacyLevel
    disable_duet: bool = False
    disable_stitch: bool = False
    disable_comment: bool = False
    video_cover_timestamp_ms: int | None = Field(
        default=None, ge=0, le=600_000
    )
    # Explicit disclosure values avoid silently publishing branded or
    # AI-generated content with a guessed policy state.
    brand_content_toggle: bool
    brand_organic_toggle: bool
    is_aigc: bool
    # TikTok's Direct Post UX requires an explicit Music Usage Confirmation.
    # This field is MediaRouter policy evidence and is never sent to TikTok.
    music_usage_confirmed: Literal[True]

    @field_validator("title")
    @classmethod
    def validate_utf16_title_length(cls, value: str) -> str:
        # TikTok specifies 2,200 UTF-16 code units, which differs from
        # Python/Pydantic's Unicode code-point length for astral characters.
        if len(value.encode("utf-16-le")) // 2 > 2200:
            raise ValueError("TikTok title must not exceed 2200 UTF-16 code units")
        return value

    def to_post_info(self) -> dict[str, object]:
        result: dict[str, object] = {
            "privacy_level": self.privacy_level.value,
            "title": self.title,
            "disable_duet": self.disable_duet,
            "disable_stitch": self.disable_stitch,
            "disable_comment": self.disable_comment,
            "brand_content_toggle": self.brand_content_toggle,
            "brand_organic_toggle": self.brand_organic_toggle,
            "is_aigc": self.is_aigc,
        }
        if self.video_cover_timestamp_ms is not None:
            result["video_cover_timestamp_ms"] = self.video_cover_timestamp_ms
        return result
