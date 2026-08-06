from __future__ import annotations

import base64
import hashlib
import re
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta, timezone
from typing import TypeVar
from urllib.parse import urlparse

from app.core.config import Settings
from app.core.logger import get_logger
from app.social.domain.enums import AccountStatus, ConnectionStrategy
from app.social.domain.errors import (
    SocialPermissionDeniedError,
    SocialProviderNotImplementedError,
    SocialProviderUnavailableError,
    SocialReauthRequiredError,
)
from app.social.oauth.state import OAuthStateService
from app.social.providers.registry import ProviderRegistry
from app.social.schemas.accounts import SocialAccountConnectRequest, SocialConnectResponse
from app.social.services.account_service import AccountService
from app.social.services.audit_service import SocialAuditService

logger = get_logger(__name__)
_Result = TypeVar("_Result")


class OAuthService:
    def __init__(
        self,
        settings: Settings,
        providers: ProviderRegistry,
        states: OAuthStateService,
        accounts: AccountService,
        audit: SocialAuditService,
    ) -> None:
        self.settings = settings
        self.providers = providers
        self.states = states
        self.accounts = accounts
        self.audit = audit

    def _redirect_uri(self, provider: str, requested: object | None) -> str:
        # Providers that require an explicitly registered full callback keep
        # that value in backend configuration. Validation remains in this
        # common OAuth service; provider adapters never accept a caller-owned
        # callback or create a parallel state system.
        explicit_redirects = {
            "tiktok": (
                self.settings.tiktok_redirect_uri,
                "TIKTOK_REDIRECT_URI",
            ),
            "x": (self.settings.x_redirect_uri, "X_REDIRECT_URI"),
            "linkedin": (
                self.settings.linkedin_redirect_uri,
                "LINKEDIN_REDIRECT_URI",
            ),
        }
        explicit = explicit_redirects.get(provider)
        if explicit is not None:
            configured_redirect, variable_name = explicit
            if not configured_redirect.strip():
                raise SocialPermissionDeniedError(
                    f"{variable_name} is required for {provider} OAuth connections."
                )
            # Both providers compare the token-exchange redirect URI with the
            # authorization request byte-for-byte. A trailing slash is
            # significant and is rejected because it is not our API route.
            expected = configured_redirect.strip()
            parsed = urlparse(expected)
            local_hosts = {"localhost", "127.0.0.1", "::1"}
            callback_path = f"/v1/social/accounts/{provider}/callback"
            if (
                not parsed.netloc
                or parsed.username
                or parsed.password
                or parsed.query
                or parsed.fragment
                or parsed.path != callback_path
                or (parsed.scheme != "https" and parsed.hostname not in local_hosts)
            ):
                raise SocialPermissionDeniedError(
                    f"{variable_name} must be an HTTPS {provider} callback URI "
                    "owned by this backend."
                )
            if requested and str(requested) != expected:
                raise SocialPermissionDeniedError(
                    "OAuth redirect URI does not match server configuration."
                )
            return expected
        configured = self.settings.social_oauth_redirect_base_url.strip().rstrip("/")
        if not configured:
            raise SocialPermissionDeniedError(
                "SOCIAL_OAUTH_REDIRECT_BASE_URL is required for OAuth account connections."
            )
        parsed = urlparse(configured)
        local_hosts = {"localhost", "127.0.0.1", "::1"}
        if not parsed.netloc or parsed.query or parsed.fragment or (
            parsed.scheme != "https" and parsed.hostname not in local_hosts
        ):
            raise SocialPermissionDeniedError(
                "SOCIAL_OAUTH_REDIRECT_BASE_URL must be an HTTPS backend origin."
            )
        expected = f"{configured}/v1/social/accounts/{provider}/callback"
        if requested and str(requested).rstrip("/") != expected:
            raise SocialPermissionDeniedError(
                "OAuth redirect URI does not match server configuration."
            )
        return expected

    async def connect(
        self,
        *,
        provider: str,
        workspace_id: str,
        user_id: str,
        payload: SocialAccountConnectRequest,
    ) -> SocialConnectResponse:
        adapter = self.providers.get(provider)
        if adapter.capabilities.connection_strategy != ConnectionStrategy.OAUTH:
            raise SocialProviderNotImplementedError(
                f"{provider} uses {adapter.capabilities.connection_strategy.value}; its secure connection flow is not implemented yet."
            )
        redirect_uri = self._redirect_uri(provider, payload.redirect_uri)
        account_type = adapter.resolve_account_type(payload.account_type)
        if payload.authorization_purpose == "analytics":
            purpose_scopes = adapter.analytics_scopes(account_type)
        elif payload.authorization_purpose == "publishing":
            purpose_scopes = adapter.publishing_scopes(account_type)
        else:
            purpose_scopes = []
        additional_scopes = [
            *adapter.account_type_scopes(account_type),
            *purpose_scopes,
        ]
        requested_scopes = list(
            dict.fromkeys(
                [*adapter.capabilities.required_scopes, *additional_scopes]
            )
        )
        state = await self.states.create(
            provider=adapter.provider,
            workspace_id=workspace_id,
            user_id=user_id,
            redirect_uri=redirect_uri,
            requested_account_type=account_type,
            requested_scopes=requested_scopes,
        )
        verifier = (
            self.states.code_verifier(state) if adapter.pkce_supported else None
        )
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
            .rstrip(b"=")
            .decode()
            if verifier
            else None
        )
        authorization_url = await adapter.get_authorization_url(
            state=state.state,
            redirect_uri=redirect_uri,
            code_challenge=challenge,
            additional_scopes=additional_scopes,
        )
        return SocialConnectResponse(
            provider=adapter.capabilities.provider,
            connection_strategy=adapter.capabilities.connection_strategy,
            authorization_url=authorization_url,
            state_expires_at=state.expires_at,
        )

    async def callback(self, *, provider: str, state: str, code: str) -> object:
        adapter = self.providers.get(provider)
        stored_state = await self.states.consume(state=state, provider=adapter.provider)
        token = await adapter.exchange_code(
            code=code,
            redirect_uri=stored_state.redirect_uri,
            code_verifier=(
                self.states.code_verifier(stored_state)
                if adapter.pkce_supported
                else None
            ),
        )
        discovered = await adapter.discover_accounts(
            token, account_type=stored_state.requested_account_type
        )
        if not discovered:
            raise SocialProviderUnavailableError(
                f"{adapter.provider} returned no discoverable accounts."
            )
        expires_in = token.get("expires_in")
        expires_at = (
            datetime.now(timezone.utc) + timedelta(seconds=int(expires_in))
            if expires_in is not None
            else None
        )
        scopes = self._scopes(token.get("scope")) or list(
            stored_state.requested_scopes or []
        )
        persisted: list[object] = []
        seen_external_ids: set[str] = set()
        for account in discovered:
            external_id = account.get("external_account_id")
            if not isinstance(external_id, str) or not external_id:
                raise SocialProviderUnavailableError(
                    f"{adapter.provider} returned an account without a stable identity."
                )
            if external_id in seen_external_ids:
                continue
            seen_external_ids.add(external_id)
            requested_status = account.get("connection_status", "connected")
            if requested_status not in {
                AccountStatus.CONNECTED.value,
                AccountStatus.PENDING.value,
            }:
                raise SocialProviderUnavailableError(
                    f"{adapter.provider} returned an invalid account connection status."
                )
            connected, reauthorized = await self.accounts.create_discovered(
                workspace_id=stored_state.workspace_id,
                provider=adapter.provider,
                account_data=account,
                token=token,
                expires_at=expires_at,
                scopes=scopes,
                token_type=(
                    str(token.get("token_type"))
                    if token.get("token_type")
                    else None
                ),
                status=AccountStatus(requested_status),
            )
            persisted.append(connected)
            await self.audit.record(
                workspace_id=stored_state.workspace_id,
                api_key_id=stored_state.user_id,
                event_type=(
                    "SOCIAL_ACCOUNT_DISCOVERED"
                    if connected.status == AccountStatus.PENDING
                    else "SOCIAL_ACCOUNT_REAUTHORIZED"
                    if reauthorized
                    else "SOCIAL_ACCOUNT_CONNECTED"
                ),
                provider=adapter.provider,
                social_account_id=connected.id,
            )
        if not persisted:
            raise SocialProviderUnavailableError(
                f"{adapter.provider} returned no unique discoverable accounts."
            )
        return persisted[0]

    async def callback_denied(self, *, provider: str, state: str) -> None:
        """Consume a valid state even when an OAuth provider returns an error."""
        adapter = self.providers.get(provider)
        await self.states.consume(state=state, provider=adapter.provider)
        raise SocialPermissionDeniedError("Provider authorization was denied or cancelled.")

    async def token_for_request(self, *, workspace_id: str, account_id: str) -> dict[str, object]:
        """Retrieve, refresh once when needed, and return a provider token.

        TokenService remains the only token reader.  The OAuth service owns
        provider refresh orchestration so callers cannot accidentally bypass
        expiration and reauthorization rules.
        """
        account = await self.accounts.repository.get(workspace_id, account_id)
        if account.status == AccountStatus.REAUTH_REQUIRED.value:
            raise SocialReauthRequiredError("The social account requires reauthorization.")
        authorization = await self.accounts.tokens.authorization_metadata(
            workspace_id, account_id
        )
        if authorization is None or authorization["revoked"]:
            await self.accounts.repository.set_status(
                workspace_id, account_id, AccountStatus.REAUTH_REQUIRED.value
            )
            raise SocialReauthRequiredError("The social account requires reauthorization.")
        expires_at = authorization["expires_at"]
        now = datetime.now(timezone.utc)
        if expires_at is not None:
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if expires_at <= now + timedelta(seconds=60):
                try:
                    await self.refresh(workspace_id=workspace_id, account_id=account_id)
                except Exception as exc:
                    await self.accounts.repository.set_status(
                        workspace_id, account_id, AccountStatus.REAUTH_REQUIRED.value
                    )
                    if isinstance(exc, SocialReauthRequiredError):
                        raise
                    raise SocialReauthRequiredError(
                        "The social account requires reauthorization."
                    ) from exc
        # `account` is intentionally fetched above for tenant validation even
        # when there is no expiry timestamp.
        del account
        token = await self.accounts.tokens.retrieve(workspace_id, account_id)
        # Non-secret scope evidence travels only inside the trusted backend
        # operation. It lets adapters distinguish write-only consent from
        # optional read permissions without reaching around TokenService.
        token["_mediarouter_granted_scopes"] = list(
            authorization.get("scopes") or []
        )
        return token

    async def execute_with_reauth_retry(
        self,
        *,
        workspace_id: str,
        account_id: str,
        operation: Callable[[dict[str, object]], Awaitable[_Result]],
    ) -> _Result:
        """Execute a provider call with one bounded refresh/retry for a 401.

        Provider adapters are deliberately credential-store agnostic.  Keeping
        the retry here preserves TokenService as the only token reader and
        ensures synchronous API paths cannot loop on an unauthorized token.
        """
        token = await self.token_for_request(
            workspace_id=workspace_id, account_id=account_id
        )
        try:
            return await operation(token)
        except SocialReauthRequiredError:
            try:
                await self.refresh(workspace_id=workspace_id, account_id=account_id)
                refreshed = await self.token_for_request(
                    workspace_id=workspace_id, account_id=account_id
                )
                return await operation(refreshed)
            except SocialReauthRequiredError:
                await self.accounts.repository.set_status(
                    workspace_id, account_id, AccountStatus.REAUTH_REQUIRED.value
                )
                raise
            except Exception as exc:
                await self.accounts.repository.set_status(
                    workspace_id, account_id, AccountStatus.REAUTH_REQUIRED.value
                )
                raise SocialReauthRequiredError(
                    "The social account requires reauthorization."
                ) from exc

    async def refresh(self, *, workspace_id: str, account_id: str) -> object:
        account = await self.accounts.repository.get(workspace_id, account_id)
        adapter = self.providers.get(account.provider)
        current = await self.accounts.tokens.retrieve(
            workspace_id, account_id, allow_expired=True
        )
        try:
            refreshed = await adapter.refresh_token(current)
        except SocialReauthRequiredError:
            await self.accounts.repository.set_status(
                workspace_id, account_id, AccountStatus.REAUTH_REQUIRED.value
            )
            raise
        authorization = await self.accounts.tokens.authorization_metadata(
            workspace_id, account_id
        )
        expires_in = refreshed.get("expires_in")
        expires_at = (
            datetime.now(timezone.utc) + timedelta(seconds=int(expires_in))
            if expires_in is not None
            else authorization["expires_at"] if authorization else None
        )
        scopes = (
            self._scopes(refreshed.get("scope"))
            if refreshed.get("scope")
            else list(authorization["scopes"]) if authorization else []
        )
        await self.accounts.tokens.store(
            workspace_id,
            account_id,
            refreshed,
            expires_at=expires_at,
            scopes=scopes,
            token_type=(
                str(refreshed.get("token_type"))
                if refreshed.get("token_type")
                else authorization["token_type"] if authorization else None
            ),
        )
        await self.accounts.repository.set_status(workspace_id, account_id, "connected")
        logger.info(
            "social_token_refreshed",
            extra={"workspace_id": workspace_id, "social_account_id": account_id, "provider": account.provider},
        )
        return await self.accounts.get(workspace_id, account_id)

    @staticmethod
    def _scopes(value: object) -> list[str]:
        """Normalize OAuth providers that return comma- or space-separated scopes."""

        if not isinstance(value, str):
            return []
        return [scope for scope in re.split(r"[\s,]+", value.strip()) if scope]
