from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select

from app.social.database import SocialDatabase
from app.social.domain.errors import SocialAccountNotFoundError
from app.social.models import SocialAccount, SocialAccountToken


class TokenRepository:
    """Token persistence is intentionally accessible only through TokenService."""

    def __init__(self, database: SocialDatabase) -> None:
        self.database = database

    async def get(
        self, workspace_id: str, account_id: str
    ) -> SocialAccountToken | None:
        """Return a token record only within its owning tenant context."""
        async with self.database.session(workspace_id) as session:
            return await session.scalar(
                select(SocialAccountToken)
                .join(
                    SocialAccount,
                    SocialAccount.id == SocialAccountToken.social_account_id,
                )
                .where(
                    SocialAccountToken.social_account_id == account_id,
                    SocialAccount.workspace_id == workspace_id,
                )
            )

    async def save(
        self, workspace_id: str, record: SocialAccountToken
    ) -> SocialAccountToken:
        async with self.database.session(workspace_id) as session:
            owner = await session.scalar(
                select(SocialAccount.id).where(
                    SocialAccount.id == record.social_account_id,
                    SocialAccount.workspace_id == workspace_id,
                )
            )
            if owner is None:
                raise SocialAccountNotFoundError("Social account was not found.")
            existing = await session.scalar(
                select(SocialAccountToken)
                .join(
                    SocialAccount,
                    SocialAccount.id == SocialAccountToken.social_account_id,
                )
                .where(
                    SocialAccountToken.social_account_id == record.social_account_id,
                    SocialAccount.workspace_id == workspace_id,
                )
            )
            if existing:
                existing.access_token_secret_id = record.access_token_secret_id
                existing.refresh_token_secret_id = record.refresh_token_secret_id
                existing.encrypted_payload = record.encrypted_payload
                existing.expires_at = record.expires_at
                existing.scopes = record.scopes
                existing.token_type = record.token_type
                existing.last_refreshed_at = datetime.now(timezone.utc)
                existing.revoked_at = None
                await session.commit()
                return existing
            session.add(record)
            await session.commit()
            await session.refresh(record)
            return record

    async def revoke(self, workspace_id: str, account_id: str) -> None:
        async with self.database.session(workspace_id) as session:
            record = await session.scalar(
                select(SocialAccountToken)
                .join(
                    SocialAccount,
                    SocialAccount.id == SocialAccountToken.social_account_id,
                )
                .where(
                    SocialAccountToken.social_account_id == account_id,
                    SocialAccount.workspace_id == workspace_id,
                )
            )
            if record:
                record.revoked_at = datetime.now(timezone.utc)
                record.encrypted_payload = None
                await session.commit()
