from __future__ import annotations

from sqlalchemy import select

from app.security.database import SecurityDatabase
from app.security.models import AuditLog


class AuditService:
    def __init__(self, database: SecurityDatabase) -> None:
        self.database = database

    async def record(
        self,
        *,
        request_id: str,
        api_key_id: str,
        key_name: str,
        ip_address: str | None,
        user_agent: str | None,
        endpoint: str,
        http_method: str,
        response_code: int,
        processing_time_ms: int,
        bytes_uploaded: int,
        bytes_downloaded: int,
    ) -> None:
        async with self.database.session() as session:
            session.add(
                AuditLog(
                    request_id=request_id,
                    api_key_id=api_key_id,
                    key_name=key_name,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    endpoint=endpoint,
                    http_method=http_method,
                    response_code=response_code,
                    processing_time_ms=processing_time_ms,
                    bytes_uploaded=bytes_uploaded,
                    bytes_downloaded=bytes_downloaded,
                )
            )
            await session.commit()

    async def list(self, *, offset: int = 0, limit: int = 100) -> list[AuditLog]:
        async with self.database.session() as session:
            return list(
                (
                    await session.scalars(
                        select(AuditLog)
                        .order_by(AuditLog.created_at.desc())
                        .offset(offset)
                        .limit(limit)
                    )
                ).all()
            )
