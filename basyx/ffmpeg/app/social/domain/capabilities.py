from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.social.domain.enums import ConnectionStrategy, Provider


class ProviderCapabilities(BaseModel):
    """Provider metadata consumed by every transport and UI."""

    model_config = ConfigDict(extra="forbid")

    provider: Provider
    connection_strategy: ConnectionStrategy
    video: bool = False
    video_upload: bool = False
    video_status: bool = False
    channel_metadata: bool = False
    image: bool = False
    text: bool = False
    link: bool = False
    carousel: bool = False
    direct_publish: bool = False
    draft_upload: bool = False
    scheduled_publish: bool = False
    native_scheduling: bool = False
    analytics: bool = False
    delete_post: bool = False
    personal_publishing: bool = False
    organization_publishing: bool = False
    implementation_status: str = "foundation"
    account_types: list[str] = Field(default_factory=list)
    required_scopes: list[str] = Field(default_factory=list)
    optional_scopes: list[str] = Field(default_factory=list)
    # Publishing access is requested only after an explicit user action. This
    # prevents provider-product approval scopes from being silently added to a
    # foundation/account-discovery connection.
    publishing_required_scopes: list[str] = Field(default_factory=list)
    # Providers such as LinkedIn authorize member and organization publishing
    # independently. Keeping this mapping in capability metadata lets every
    # transport render the right elevation without requesting a scope for a
    # different account type.
    account_type_publishing_scopes: dict[str, list[str]] = Field(
        default_factory=dict
    )
    # Additional authorization is always opt-in. These scopes are never
    # appended to a normal OAuth connection request.
    analytics_required_scopes: list[str] = Field(default_factory=list)
    # Analytics consent can differ by account type. For example, LinkedIn
    # member post analytics requires a restricted member-read scope while
    # organization post statistics require organization-admin reporting access.
    account_type_analytics_scopes: dict[str, list[str]] = Field(
        default_factory=dict
    )
    # Transport-neutral metadata consumed by dynamic clients. Provider-owned
    # runtime choices are fetched from the account publish-options endpoint.
    publish_metadata_schema: dict[str, object] = Field(default_factory=dict)

    @property
    def publish_supported(self) -> bool:
        return self.direct_publish or self.draft_upload
