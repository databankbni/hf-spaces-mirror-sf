from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator

from app.core.enums import StrEnum


class LinkedInPostType(StrEnum):
    TEXT = "text"
    IMAGE = "image"
    VIDEO = "video"
    LINK = "link"


class LinkedInLinkMetadata(BaseModel):
    """Explicit article fields; LinkedIn's Posts API does not scrape URLs."""

    model_config = ConfigDict(extra="forbid")

    source: HttpUrl
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=256)

    @field_validator("title", "description")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("LinkedIn article fields must not be blank")
        return value


class LinkedInPostMetadata(BaseModel):
    """Typed organic subset of LinkedIn's current versioned Posts API.

    Provider media URNs and author URNs are deliberately absent: MediaRouter
    derives them server-side from the selected SocialAccount and owned asset.
    """

    model_config = ConfigDict(extra="forbid")

    post_type: LinkedInPostType
    commentary: str | None = Field(default=None, max_length=3000)
    visibility: Literal["PUBLIC"] = "PUBLIC"
    is_reshare_disabled_by_author: bool = False
    image_alt_text: str | None = Field(default=None, max_length=4086)
    video_title: str | None = Field(default=None, max_length=200)
    link: LinkedInLinkMetadata | None = None

    @field_validator("commentary", "image_alt_text", "video_title")
    @classmethod
    def reject_blank_optional_text(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("LinkedIn text fields must not be blank")
        return value

    @model_validator(mode="after")
    def validate_type_contract(self) -> "LinkedInPostMetadata":
        if self.post_type == LinkedInPostType.TEXT and self.commentary is None:
            raise ValueError("LinkedIn text posts require commentary")
        if self.post_type == LinkedInPostType.LINK:
            if self.link is None:
                raise ValueError("LinkedIn link posts require typed link metadata")
        elif self.link is not None:
            raise ValueError("LinkedIn link metadata is only valid for link posts")
        if (
            self.image_alt_text is not None
            and self.post_type not in {LinkedInPostType.IMAGE, LinkedInPostType.LINK}
        ):
            raise ValueError("LinkedIn image alt text requires image content")
        if self.video_title is not None and self.post_type != LinkedInPostType.VIDEO:
            raise ValueError("LinkedIn video title requires a video post")
        return self

    def to_post_body(
        self,
        *,
        author_urn: str,
        media_urn: str | None = None,
    ) -> dict[str, object]:
        body: dict[str, object] = {
            "author": author_urn,
            "visibility": self.visibility,
            "distribution": {
                "feedDistribution": "MAIN_FEED",
                "targetEntities": [],
                "thirdPartyDistributionChannels": [],
            },
            "lifecycleState": "PUBLISHED",
            "isReshareDisabledByAuthor": self.is_reshare_disabled_by_author,
        }
        if self.commentary is not None:
            body["commentary"] = self.commentary
        if self.post_type in {LinkedInPostType.IMAGE, LinkedInPostType.VIDEO}:
            if media_urn is None:
                raise ValueError("LinkedIn media posts require an uploaded media URN")
            media: dict[str, object] = {"id": media_urn}
            if self.post_type == LinkedInPostType.IMAGE and self.image_alt_text:
                media["altText"] = self.image_alt_text
            if self.post_type == LinkedInPostType.VIDEO and self.video_title:
                media["title"] = self.video_title
            body["content"] = {"media": media}
        elif self.post_type == LinkedInPostType.LINK:
            assert self.link is not None
            article: dict[str, object] = {
                "source": str(self.link.source),
                "title": self.link.title,
                "description": self.link.description,
            }
            if media_urn is not None:
                article["thumbnail"] = media_urn
            body["content"] = {"article": article}
        return body
