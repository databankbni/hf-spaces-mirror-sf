from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.social.database import SocialDatabase
from app.social.domain.errors import SocialMediaInvalidError
from app.social.models import SocialMediaAsset


class SocialMediaAssetRepository:
    def __init__(self, database: SocialDatabase) -> None:
        self.database = database

    async def get(self, workspace_id: str, asset_id: str) -> SocialMediaAsset:
        async with self.database.session(workspace_id) as session:
            record = await session.scalar(
                select(SocialMediaAsset).where(
                    SocialMediaAsset.id == asset_id,
                    SocialMediaAsset.workspace_id == workspace_id,
                )
            )
            if record is None:
                raise SocialMediaInvalidError("Media asset was not found in this workspace.")
            return record

    async def list(self, workspace_id: str, *, offset: int = 0, limit: int = 100) -> list[SocialMediaAsset]:
        async with self.database.session(workspace_id) as session:
            return list(
                (
                    await session.scalars(
                        select(SocialMediaAsset)
                        .where(SocialMediaAsset.workspace_id == workspace_id)
                        .order_by(SocialMediaAsset.created_at.desc())
                        .offset(offset)
                        .limit(limit)
                    )
                ).all()
            )

    async def create(self, record: SocialMediaAsset) -> SocialMediaAsset:
        try:
            async with self.database.session(record.workspace_id) as session:
                session.add(record)
                await session.commit()
                await session.refresh(record)
                return record
        except IntegrityError:
            async with self.database.session(record.workspace_id) as session:
                existing = await session.scalar(
                    select(SocialMediaAsset).where(
                        SocialMediaAsset.workspace_id == record.workspace_id,
                        SocialMediaAsset.request_id == record.request_id,
                        SocialMediaAsset.filename == record.filename,
                    )
                )
                if existing is None:
                    raise
                return existing
