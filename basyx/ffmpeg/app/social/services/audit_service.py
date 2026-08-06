from __future__ import annotations

from typing import Any

from app.social.database import SocialDatabase
from app.social.models import SocialAuditEvent
from app.social.security import public_provider_data


class SocialAuditService:
    def __init__(self, database: SocialDatabase) -> None:
        self.database = database

    async def record(
        self,
        *,
        workspace_id: str,
        event_type: str,
        api_key_id: str | None = None,
        request_id: str | None = None,
        provider: str | None = None,
        social_account_id: str | None = None,
        social_post_id: str | None = None,
        social_job_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        async with self.database.session(workspace_id) as session:
            session.add(
                SocialAuditEvent(
                    workspace_id=workspace_id,
                    api_key_id=api_key_id,
                    event_type=event_type,
                    provider=provider,
                    social_account_id=social_account_id,
                    social_post_id=social_post_id,
                    social_job_id=social_job_id,
                    request_id=request_id,
                    metadata_json=public_provider_data(metadata or {}),
                )
            )
            await session.commit()
