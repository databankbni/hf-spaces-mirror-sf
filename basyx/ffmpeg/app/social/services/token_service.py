from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import text

from app.core.config import Settings
from app.social.domain.errors import SocialProviderUnavailableError, SocialReauthRequiredError
from app.social.models import SocialAccountToken
from app.social.oauth.encryption import TokenCipher
from app.social.repositories.tokens import TokenRepository


class TokenService:
    """Only component allowed to retrieve provider credentials."""

    def __init__(self, repository: TokenRepository, settings: Settings, cipher: TokenCipher) -> None:
        self.repository = repository
        self.settings = settings
        self.cipher = cipher

    async def _vault_store(self, value: str, name: str) -> str:
        async with self.repository.database.session() as session:
            secret_id = await session.scalar(
                text("select vault.create_secret(:secret, :name, :description)"),
                {"secret": value, "name": name, "description": "MediaRouter social credential"},
            )
            await session.commit()
        return str(secret_id)

    async def _vault_get(self, secret_id: str) -> str | None:
        async with self.repository.database.session() as session:
            value = await session.scalar(
                text("select decrypted_secret from vault.decrypted_secrets where id = cast(:id as uuid)"),
                {"id": secret_id},
            )
        return str(value) if value is not None else None

    async def _vault_delete(self, secret_id: str) -> None:
        async with self.repository.database.session() as session:
            await session.execute(text("delete from vault.secrets where id = cast(:id as uuid)"), {"id": secret_id})
            await session.commit()

    async def store(
        self,
        workspace_id: str,
        account_id: str,
        token: dict[str, Any],
        *,
        expires_at: datetime | None = None,
        scopes: list[str] | None = None,
        token_type: str | None = None,
    ) -> None:
        previous = await self.repository.get(workspace_id, account_id)
        merged = dict(token)
        if previous is not None and not merged.get("refresh_token"):
            try:
                current = await self.retrieve(
                    workspace_id, account_id, allow_expired=True
                )
                if current.get("refresh_token"):
                    merged["refresh_token"] = current["refresh_token"]
            except SocialReauthRequiredError:
                pass
        if self.settings.supabase_vault_enabled:
            if not self.repository.database.database_url.startswith(("postgresql", "postgres")):
                raise SocialProviderUnavailableError("Supabase Vault requires a Postgres SOCIAL_DATABASE_URL.")
            access = str(merged.get("access_token", ""))
            if not access:
                raise SocialProviderUnavailableError("The provider did not return an access token.")
            access_id = await self._vault_store(access, f"social:{account_id}:access")
            try:
                refresh_id = await self._vault_store(str(merged["refresh_token"]), f"social:{account_id}:refresh") if merged.get("refresh_token") else None
            except Exception:
                await self._vault_delete(access_id)
                raise
            payload = None
        else:
            access_id = refresh_id = None
            payload = self.cipher.encrypt(merged)
        try:
            await self.repository.save(
                workspace_id,
                SocialAccountToken(
                    social_account_id=account_id,
                    access_token_secret_id=access_id,
                    refresh_token_secret_id=refresh_id,
                    encrypted_payload=payload,
                    expires_at=expires_at,
                    scopes=scopes or [],
                    token_type=token_type,
                ),
            )
        except Exception:
            if self.settings.supabase_vault_enabled:
                for secret_id in (access_id, refresh_id):
                    if secret_id:
                        await self._vault_delete(secret_id)
            raise
        if self.settings.supabase_vault_enabled and previous:
            for old, new in (
                (previous.access_token_secret_id, access_id),
                (previous.refresh_token_secret_id, refresh_id),
            ):
                if old and old != new:
                    await self._vault_delete(old)

    async def retrieve(
        self,
        workspace_id: str,
        account_id: str,
        *,
        allow_expired: bool = False,
    ) -> dict[str, Any]:
        record = await self.repository.get(workspace_id, account_id)
        if record is None or record.revoked_at is not None:
            raise SocialReauthRequiredError("The social account requires reauthorization.")
        if record.expires_at is not None and not allow_expired:
            expires_at = record.expires_at
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if expires_at <= datetime.now(timezone.utc):
                raise SocialReauthRequiredError("The social account token has expired.")
        if record.encrypted_payload:
            return self.cipher.decrypt(record.encrypted_payload)
        if record.access_token_secret_id:
            access = await self._vault_get(record.access_token_secret_id)
            if access is None:
                raise SocialProviderUnavailableError("The configured Vault adapter could not retrieve this token.")
            result: dict[str, Any] = {"access_token": access}
            if record.refresh_token_secret_id:
                refresh = await self._vault_get(record.refresh_token_secret_id)
                if refresh is not None:
                    result["refresh_token"] = refresh
            return result
        raise SocialReauthRequiredError("The social account requires reauthorization.")

    async def granted_scopes(self, workspace_id: str, account_id: str) -> set[str]:
        """Return non-secret authorization metadata through the credential boundary."""
        record = await self.repository.get(workspace_id, account_id)
        if record is None or record.revoked_at is not None:
            raise SocialReauthRequiredError(
                "The social account requires reauthorization."
            )
        return set(record.scopes)

    async def authorization_metadata(
        self, workspace_id: str, account_id: str
    ) -> dict[str, Any] | None:
        """Return only non-secret token lifecycle metadata.

        OAuth orchestration needs expiry, scope, and token-type information,
        but must not reach into TokenRepository or receive secret identifiers.
        Keeping this method on TokenService preserves one audited credential
        boundary for both secret and non-secret authorization state.
        """

        record = await self.repository.get(workspace_id, account_id)
        if record is None:
            return None
        return {
            "expires_at": record.expires_at,
            "scopes": list(record.scopes),
            "token_type": record.token_type,
            "revoked": record.revoked_at is not None,
        }

    async def revoke(self, workspace_id: str, account_id: str) -> None:
        record = await self.repository.get(workspace_id, account_id)
        if record:
            for secret_id in (record.access_token_secret_id, record.refresh_token_secret_id):
                if secret_id:
                    await self._vault_delete(secret_id)
        await self.repository.revoke(workspace_id, account_id)
