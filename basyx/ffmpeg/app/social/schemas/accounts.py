from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from app.social.domain.capabilities import ProviderCapabilities
from app.social.domain.enums import AccountStatus, ConnectionStrategy, Provider
from app.social.security import public_provider_data


class SocialProviderView(BaseModel):
    provider: Provider
    connection_strategy: ConnectionStrategy
    capabilities: ProviderCapabilities
    available: bool
    configured: bool


class SocialAccountConnectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    redirect_uri: HttpUrl | None = None
    account_type: str | None = Field(default=None, max_length=64)
    # Provider-product scopes are never silently added to a normal connection.
    # Clients must explicitly choose analytics or publishing elevation.
    authorization_purpose: Literal["connection", "publishing", "analytics"] = (
        "connection"
    )


class SocialConnectResponse(BaseModel):
    provider: Provider
    connection_strategy: ConnectionStrategy
    authorization_url: str | None = None
    state_expires_at: datetime | None = None


class SocialAccountSelectionRequest(BaseModel):
    """Workspace-owned pending discovery candidates selected for connection."""

    model_config = ConfigDict(extra="forbid")

    account_ids: list[
        Annotated[
            str,
            Field(
                min_length=36,
                max_length=36,
                pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
            ),
        ]
    ] = Field(min_length=1, max_length=100)


class SocialPublishOptionsView(BaseModel):
    account_id: str
    provider: Provider
    options: dict[str, Any] = Field(default_factory=dict)


class SocialAccountView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    provider: Provider
    account_type: str
    external_account_id: str
    username: str | None = None
    display_name: str | None = None
    avatar_url: str | None = None
    status: AccountStatus
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime
    last_synced_at: datetime | None = None

    @classmethod
    def from_record(cls, record: object) -> "SocialAccountView":
        data = {
            key: value
            for key, value in vars(record).items()
            if not key.startswith("_") and key != "metadata_json"
        }
        data["metadata"] = public_provider_data(getattr(record, "metadata_json", {}))
        return cls.model_validate(data)
