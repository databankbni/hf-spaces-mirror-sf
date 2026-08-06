from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator


_X_ID = re.compile(r"^[0-9]{1,19}$")


class XReplyMetadata(BaseModel):
    """The supported subset of X's current reply object."""

    model_config = ConfigDict(extra="forbid")

    in_reply_to_tweet_id: str = Field(min_length=1, max_length=19)
    auto_populate_reply_metadata: bool | None = None

    @field_validator("in_reply_to_tweet_id")
    @classmethod
    def validate_tweet_id(cls, value: str) -> str:
        if _X_ID.fullmatch(value) is None:
            raise ValueError("X tweet IDs must contain 1 to 19 ASCII digits")
        return value


class XPostMetadata(BaseModel):
    """Typed subset of the current X Create Post request contract.

    Quote-posting is deliberately absent because X documents it as an
    Enterprise-only feature. Media IDs are generated server-side from the
    workspace-owned MediaAsset and are never accepted from callers.
    """

    model_config = ConfigDict(extra="forbid")

    text: str | None = Field(default=None, max_length=280)
    reply: XReplyMetadata | None = None

    @field_validator("text")
    @classmethod
    def validate_text(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("X post text must not be blank")
        return value

    def to_post_payload(self, media_ids: list[str] | None = None) -> dict[str, object]:
        payload: dict[str, object] = {}
        if self.text is not None:
            payload["text"] = self.text
        if self.reply is not None:
            payload["reply"] = self.reply.model_dump(exclude_none=True)
        if media_ids:
            payload["media"] = {"media_ids": list(media_ids)}
        return payload
