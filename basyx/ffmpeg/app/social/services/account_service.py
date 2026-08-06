from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError

from app.core.logger import get_logger
from app.social.domain.enums import AccountStatus
from app.social.domain.errors import SocialPermissionDeniedError, SocialReauthRequiredError
from app.social.models import SocialAccount
from app.social.providers.registry import ProviderRegistry
from app.social.repositories.accounts import AccountRepository
from app.social.schemas.accounts import SocialAccountView, SocialProviderView
from app.social.services.token_service import TokenService

logger = get_logger(__name__)


class AccountService:
    def __init__(
        self,
        repository: AccountRepository,
        tokens: TokenService,
        providers: ProviderRegistry,
    ) -> None:
        self.repository = repository
        self.tokens = tokens
        self.providers = providers

    def list_providers(self) -> list[SocialProviderView]:
        result: list[SocialProviderView] = []
        for adapter in self.providers.list():
            status = adapter.capabilities.implementation_status
            configured = bool(getattr(adapter, "client_id", ""))
            if status == "implemented":
                configured = configured and bool(getattr(adapter, "_client_secret", ""))
                configured = configured and bool(
                    getattr(adapter, "configuration_ready", True)
                )
            result.append(
                SocialProviderView(
                    provider=adapter.capabilities.provider,
                    connection_strategy=adapter.capabilities.connection_strategy,
                    capabilities=adapter.capabilities,
                    available=status == "implemented" and configured,
                    configured=configured,
                )
            )
        return result

    def get_provider(self, provider: str) -> SocialProviderView:
        adapter = self.providers.get(provider)
        return next(item for item in self.list_providers() if item.provider == adapter.capabilities.provider)

    async def list(
        self, workspace_id: str, *, offset: int = 0, limit: int = 100
    ) -> list[SocialAccountView]:
        records = await self.repository.list(workspace_id, offset=offset, limit=limit)
        return [SocialAccountView.from_record(record) for record in records]

    async def get(self, workspace_id: str, account_id: str) -> SocialAccountView:
        return SocialAccountView.from_record(await self.repository.get(workspace_id, account_id))

    async def create_connected(
        self,
        *,
        workspace_id: str,
        provider: str,
        account_data: dict[str, object],
        token: dict[str, object],
        expires_at: datetime | None,
        scopes: list[str],
        token_type: str | None,
    ) -> tuple[SocialAccountView, bool]:
        return await self.create_discovered(
            workspace_id=workspace_id,
            provider=provider,
            account_data=account_data,
            token=token,
            expires_at=expires_at,
            scopes=scopes,
            token_type=token_type,
            status=AccountStatus.CONNECTED,
        )

    async def create_discovered(
        self,
        *,
        workspace_id: str,
        provider: str,
        account_data: dict[str, object],
        token: dict[str, object],
        expires_at: datetime | None,
        scopes: list[str],
        token_type: str | None,
        status: AccountStatus,
    ) -> tuple[SocialAccountView, bool]:
        """Upsert one provider-discovered identity and secure its credential.

        Multi-identity providers use ``pending`` for selectable candidates.
        An already connected identity is never demoted merely because it was
        rediscovered during another authorization callback.
        """

        external_account_id = str(account_data["external_account_id"])
        values = {
            "account_type": str(account_data.get("account_type") or "user"),
            "username": str(account_data["username"]) if account_data.get("username") else None,
            "display_name": str(account_data["display_name"]) if account_data.get("display_name") else None,
            "avatar_url": str(account_data["avatar_url"]) if account_data.get("avatar_url") else None,
            "metadata": dict(account_data.get("metadata") or {}),
        }
        existing = await self.repository.get_by_external(
            workspace_id, provider, external_account_id
        )
        reauthorized = existing is not None
        persisted_status = status.value
        if (
            existing is not None
            and existing.status == AccountStatus.CONNECTED.value
            and status == AccountStatus.PENDING
        ):
            persisted_status = AccountStatus.CONNECTED.value
        if existing is not None:
            record = await self.repository.update_connection(
                workspace_id, existing.id, status=persisted_status, **values
            )
        else:
            record = SocialAccount(
                workspace_id=workspace_id,
                provider=provider,
                external_account_id=external_account_id,
                status=persisted_status,
                account_type=values["account_type"],
                username=values["username"],
                display_name=values["display_name"],
                avatar_url=values["avatar_url"],
                metadata_json=values["metadata"],
            )
            try:
                record = await self.repository.create(record)
            except IntegrityError:
                # The database unique constraint is authoritative when two
                # callbacks for the same channel race. Reuse that account and
                # replace credentials rather than surfacing a duplicate.
                duplicate = await self.repository.get_by_external(
                    workspace_id, provider, external_account_id
                )
                if duplicate is None:
                    raise
                record = await self.repository.update_connection(
                    workspace_id,
                    duplicate.id,
                    status=(
                        AccountStatus.CONNECTED.value
                        if duplicate.status == AccountStatus.CONNECTED.value
                        else persisted_status
                    ),
                    **values,
                )
                reauthorized = True
        try:
            await self.tokens.store(
                workspace_id,
                record.id,
                dict(token),
                expires_at=expires_at,
                scopes=scopes,
                token_type=token_type,
            )
        except Exception:
            await self.repository.set_status(workspace_id, record.id, AccountStatus.ERROR.value)
            raise
        return SocialAccountView.from_record(record), reauthorized

    async def select_discovered(
        self, workspace_id: str, account_ids: list[str]
    ) -> list[SocialAccountView]:
        """Connect workspace-owned pending candidates without exposing tokens."""

        unique_ids = list(dict.fromkeys(account_ids))
        if not unique_ids:
            raise SocialPermissionDeniedError(
                "At least one discovered account must be selected."
            )
        accounts = await self.repository.get_many(workspace_id, unique_ids)
        for account in accounts:
            if account.status == AccountStatus.CONNECTED.value:
                continue
            if account.status != AccountStatus.PENDING.value:
                raise SocialPermissionDeniedError(
                    "Only pending discovered accounts can be selected."
                )
            authorization = await self.tokens.authorization_metadata(
                workspace_id, account.id
            )
            if authorization is None or authorization["revoked"]:
                raise SocialReauthRequiredError(
                    "The discovered account requires reauthorization."
                )
            expires_at = authorization["expires_at"]
            if expires_at is not None:
                if expires_at.tzinfo is None:
                    expires_at = expires_at.replace(tzinfo=timezone.utc)
                if expires_at <= datetime.now(timezone.utc):
                    raise SocialReauthRequiredError(
                        "The discovered account requires reauthorization."
                    )
        selected = await self.repository.set_status_many(
            workspace_id, unique_ids, AccountStatus.CONNECTED.value
        )
        return [SocialAccountView.from_record(record) for record in selected]

    async def disconnect(self, workspace_id: str, account_id: str) -> None:
        account = await self.repository.get(workspace_id, account_id)
        try:
            token = await self.tokens.retrieve(
                workspace_id, account_id, allow_expired=True
            )
            await self.providers.get(account.provider).revoke_token(token)
        except Exception:
            # Local revocation remains immediate during the provider-foundation phase.
            logger.info(
                "provider token revocation unavailable; local token revoked",
                extra={"provider": account.provider, "social_account_id": account_id},
            )
        await self.tokens.revoke(workspace_id, account_id)
        await self.repository.disconnect(workspace_id, account_id)
