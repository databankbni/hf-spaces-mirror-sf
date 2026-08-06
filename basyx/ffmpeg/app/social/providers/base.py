from __future__ import annotations

from abc import ABC
from typing import Any

from app.social.domain.capabilities import ProviderCapabilities
from app.social.domain.errors import (
    SocialCapabilityUnsupportedError,
    SocialProviderNotImplementedError,
    SocialPublishFailedError,
)


class SocialProviderAdapter(ABC):
    """Common adapter contract; unsupported functions fail explicitly."""

    capabilities: ProviderCapabilities
    # Adapters opt out only when their official web OAuth contract does not
    # define PKCE. OAuthService remains the single orchestration layer.
    pkce_supported: bool = True
    reconciliation_poll_seconds: int = 30

    @property
    def provider(self) -> str:
        return self.capabilities.provider.value

    async def get_authorization_url(
        self,
        *,
        state: str,
        redirect_uri: str,
        code_challenge: str | None = None,
        additional_scopes: list[str] | None = None,
    ) -> str:
        raise SocialProviderNotImplementedError(f"{self.provider} account connection is not implemented.")

    async def exchange_code(
        self, *, code: str, redirect_uri: str, code_verifier: str | None = None
    ) -> dict[str, Any]:
        raise SocialProviderNotImplementedError(f"{self.provider} OAuth exchange is not implemented.")

    async def refresh_token(self, token: dict[str, Any]) -> dict[str, Any]:
        raise SocialProviderNotImplementedError(f"{self.provider} token refresh is not implemented.")

    async def revoke_token(self, token: dict[str, Any]) -> None:
        raise SocialProviderNotImplementedError(f"{self.provider} token revocation is not implemented.")

    async def get_account(self, token: dict[str, Any]) -> dict[str, Any]:
        raise SocialProviderNotImplementedError(f"{self.provider} account discovery is not implemented.")

    def resolve_account_type(self, requested: str | None) -> str | None:
        """Validate an optional account-discovery target.

        OAuthService persists this value in its existing state record so a
        callback cannot switch account type (and therefore scopes) after
        authorization started. Providers with more than one identity type can
        override discovery while single-identity providers keep the existing
        one-account callback behavior.
        """

        account_types = self.capabilities.account_types
        if requested is None:
            return account_types[0] if len(account_types) == 1 else None
        normalized = requested.strip().lower()
        if normalized not in account_types:
            raise SocialCapabilityUnsupportedError(
                f"{self.provider} does not support account type '{normalized}'."
            )
        return normalized

    def account_type_scopes(self, account_type: str | None) -> list[str]:
        """Return explicit connection scopes for one validated account type."""

        del account_type
        return []

    def publishing_scopes(self, account_type: str | None) -> list[str]:
        """Return explicit write scopes for one publishable account type."""

        mapped = self.capabilities.account_type_publishing_scopes.get(
            account_type or ""
        )
        if mapped is not None:
            return list(mapped)
        return list(self.capabilities.publishing_required_scopes)

    def analytics_scopes(self, account_type: str | None) -> list[str]:
        """Return explicit analytics scopes for one account type."""

        mapped = self.capabilities.account_type_analytics_scopes.get(
            account_type or ""
        )
        if mapped is not None:
            return list(mapped)
        return list(self.capabilities.analytics_required_scopes)

    def validate_publish_account(
        self, account_type: str | None, metadata: dict[str, object]
    ) -> None:
        """Validate provider-owned account authorization evidence."""

        del account_type, metadata

    async def discover_accounts(
        self, token: dict[str, Any], *, account_type: str | None
    ) -> list[dict[str, Any]]:
        """Discover accounts through the shared OAuth callback contract."""

        del account_type
        return [await self.get_account(token)]

    async def get_capabilities(self) -> ProviderCapabilities:
        return self.capabilities

    async def get_publish_options(self, token: dict[str, Any]) -> dict[str, Any]:
        if not self.capabilities.publish_supported:
            raise SocialCapabilityUnsupportedError(
                f"{self.provider} publishing is unavailable."
            )
        raise SocialProviderNotImplementedError(
            f"{self.provider} publish options are not implemented."
        )

    async def validate_media(self, media: dict[str, Any]) -> None:
        if not self.capabilities.publish_supported:
            raise SocialProviderNotImplementedError(f"{self.provider} publishing is not implemented.")

    async def upload_media(self, token: dict[str, Any], media: dict[str, Any]) -> dict[str, Any]:
        raise SocialProviderNotImplementedError(f"{self.provider} media upload is not implemented.")

    async def publish(self, token: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        raise SocialProviderNotImplementedError(f"{self.provider} publishing is not implemented.")

    async def reconcile_pending_publish(
        self, token: dict[str, Any], payload: dict[str, Any]
    ) -> dict[str, Any] | None:
        """Find a provider post accepted before local persistence completed.

        Providers without a safe lookup-by-payload contract return ``None``;
        the durable worker then follows their normal upload/status flow.
        """

        del token, payload
        return None

    async def get_publish_status(self, token: dict[str, Any], external_id: str) -> dict[str, Any]:
        raise SocialProviderNotImplementedError(f"{self.provider} publish status is not implemented.")

    def publish_failure(self, result: dict[str, Any]) -> Exception:
        """Normalize an unsuccessful provider status without leaking its payload."""
        del result
        return SocialPublishFailedError(
            f"{self.provider} publishing did not complete successfully."
        )

    async def delete_post(self, token: dict[str, Any], external_id: str) -> None:
        if not self.capabilities.delete_post:
            raise SocialCapabilityUnsupportedError(f"{self.provider} does not support post deletion.")
        raise SocialProviderNotImplementedError(f"{self.provider} post deletion is not implemented.")

    async def get_metrics(self, token: dict[str, Any], external_id: str) -> dict[str, Any]:
        if not self.capabilities.analytics:
            raise SocialCapabilityUnsupportedError(f"{self.provider} analytics are unavailable.")
        raise SocialProviderNotImplementedError(f"{self.provider} analytics are not implemented.")
