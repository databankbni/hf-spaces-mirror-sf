from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import update

from app.social.database import SocialDatabase
from app.social.domain.errors import SocialOAuthStateError
from app.social.models import OAuthState
from app.social.oauth.encryption import TokenCipher


class OAuthStateService:
    def __init__(self, database: SocialDatabase, cipher: TokenCipher) -> None:
        self.database = database
        self.cipher = cipher

    async def create(
        self,
        *,
        provider: str,
        workspace_id: str,
        user_id: str,
        redirect_uri: str,
        requested_account_type: str | None = None,
        requested_scopes: list[str] | None = None,
        ttl_seconds: int = 600,
    ) -> OAuthState:
        record = OAuthState(
            state=secrets.token_urlsafe(32), provider=provider, workspace_id=workspace_id,
            user_id=user_id, redirect_uri=redirect_uri,
            requested_account_type=requested_account_type,
            requested_scopes=list(requested_scopes or []),
            code_verifier_encrypted=self.cipher.encrypt({"verifier": secrets.token_urlsafe(48)}),
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds),
        )
        async with self.database.session(workspace_id) as session:
            session.add(record)
            await session.commit()
            await session.refresh(record)
        return record

    async def consume(self, *, state: str, provider: str) -> OAuthState:
        now = datetime.now(timezone.utc)
        async with self.database.session() as session:
            record = await session.scalar(
                update(OAuthState)
                .where(
                    OAuthState.state == state,
                    OAuthState.provider == provider,
                    OAuthState.used_at.is_(None),
                    OAuthState.expires_at > now,
                )
                .values(used_at=now)
                .returning(OAuthState)
            )
            if record is None:
                raise SocialOAuthStateError("OAuth state is invalid, expired, or already used.")
            await session.commit()
            return record

    def code_verifier(self, record: OAuthState) -> str | None:
        if not record.code_verifier_encrypted:
            return None
        value = self.cipher.decrypt(record.code_verifier_encrypted)
        verifier = value.get("verifier")
        return str(verifier) if verifier else None
