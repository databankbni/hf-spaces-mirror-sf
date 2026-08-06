from __future__ import annotations

from sqlalchemy import select

from app.social.database import SocialDatabase
from app.social.domain.errors import SocialAccountNotFoundError
from app.social.models import SocialAccount


class AccountRepository:
    def __init__(self, database: SocialDatabase) -> None:
        self.database = database

    async def list(self, workspace_id: str, *, offset: int = 0, limit: int = 100) -> list[SocialAccount]:
        async with self.database.session(workspace_id) as session:
            return list((await session.scalars(select(SocialAccount).where(SocialAccount.workspace_id == workspace_id).order_by(SocialAccount.created_at.desc()).offset(offset).limit(limit))).all())

    async def get(self, workspace_id: str, account_id: str) -> SocialAccount:
        async with self.database.session(workspace_id) as session:
            record = await session.scalar(select(SocialAccount).where(SocialAccount.id == account_id, SocialAccount.workspace_id == workspace_id))
            if record is None:
                raise SocialAccountNotFoundError("Social account was not found.")
            return record

    async def get_many(
        self, workspace_id: str, account_ids: list[str]
    ) -> list[SocialAccount]:
        unique_ids = list(dict.fromkeys(account_ids))
        async with self.database.session(workspace_id) as session:
            records = list(
                (
                    await session.scalars(
                        select(SocialAccount).where(
                            SocialAccount.workspace_id == workspace_id,
                            SocialAccount.id.in_(unique_ids),
                        )
                    )
                ).all()
            )
        by_id = {record.id: record for record in records}
        if len(by_id) != len(unique_ids):
            raise SocialAccountNotFoundError("Social account was not found.")
        return [by_id[account_id] for account_id in unique_ids]

    async def create(self, record: SocialAccount) -> SocialAccount:
        async with self.database.session(record.workspace_id) as session:
            session.add(record)
            await session.commit()
            await session.refresh(record)
            return record

    async def get_by_external(
        self, workspace_id: str, provider: str, external_account_id: str
    ) -> SocialAccount | None:
        async with self.database.session(workspace_id) as session:
            return await session.scalar(
                select(SocialAccount).where(
                    SocialAccount.workspace_id == workspace_id,
                    SocialAccount.provider == provider,
                    SocialAccount.external_account_id == external_account_id,
                )
            )

    async def update_connection(
        self, workspace_id: str, account_id: str, *, account_type: str,
        username: str | None, display_name: str | None, avatar_url: str | None,
        metadata: dict[str, object], status: str = "connected",
    ) -> SocialAccount:
        async with self.database.session(workspace_id) as session:
            record = await session.scalar(
                select(SocialAccount).where(
                    SocialAccount.id == account_id,
                    SocialAccount.workspace_id == workspace_id,
                )
            )
            if record is None:
                raise SocialAccountNotFoundError("Social account was not found.")
            record.account_type = account_type
            record.username = username
            record.display_name = display_name
            record.avatar_url = avatar_url
            record.metadata_json = metadata
            record.status = status
            await session.commit()
            await session.refresh(record)
            return record

    async def disconnect(self, workspace_id: str, account_id: str) -> SocialAccount:
        async with self.database.session(workspace_id) as session:
            record = await session.scalar(select(SocialAccount).where(SocialAccount.id == account_id, SocialAccount.workspace_id == workspace_id))
            if record is None:
                raise SocialAccountNotFoundError("Social account was not found.")
            record.status = "disconnected"
            await session.commit()
            return record

    async def set_status(
        self, workspace_id: str, account_id: str, status: str
    ) -> SocialAccount:
        async with self.database.session(workspace_id) as session:
            record = await session.scalar(
                select(SocialAccount).where(
                    SocialAccount.id == account_id,
                    SocialAccount.workspace_id == workspace_id,
                )
            )
            if record is None:
                raise SocialAccountNotFoundError("Social account was not found.")
            record.status = status
            await session.commit()
            return record

    async def set_status_many(
        self, workspace_id: str, account_ids: list[str], status: str
    ) -> list[SocialAccount]:
        """Set a validated account selection atomically within one workspace."""

        unique_ids = list(dict.fromkeys(account_ids))
        async with self.database.session(workspace_id) as session:
            records = list(
                (
                    await session.scalars(
                        select(SocialAccount).where(
                            SocialAccount.workspace_id == workspace_id,
                            SocialAccount.id.in_(unique_ids),
                        )
                    )
                ).all()
            )
            by_id = {record.id: record for record in records}
            if len(by_id) != len(unique_ids):
                raise SocialAccountNotFoundError("Social account was not found.")
            for record in records:
                record.status = status
            await session.commit()
            return [by_id[account_id] for account_id in unique_ids]
