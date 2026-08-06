from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import event, inspect, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings
from app.social.models import SocialBase

REQUIRED_SOCIAL_TABLES = frozenset(
    {
        "social_accounts",
        "social_account_tokens",
        "social_account_capabilities",
        "media_variants",
        "social_media_assets",
        "social_campaigns",
        "social_posts",
        "social_post_targets",
        "social_post_media",
        "social_schedules",
        "social_jobs",
        "social_job_attempts",
        "oauth_states",
        "social_webhook_events",
        "social_post_metrics",
        "social_audit_events",
    }
)


class SocialDatabase:
    """Social persistence with migration-only production schema changes."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.database_url = settings.resolved_social_database_url
        self.engine: AsyncEngine = create_async_engine(self.database_url, pool_pre_ping=True)
        if self.database_url.startswith("sqlite"):
            event.listen(self.engine.sync_engine, "connect", self._configure_sqlite)
        self.session_factory = async_sessionmaker(self.engine, expire_on_commit=False, class_=AsyncSession)

    @staticmethod
    def _configure_sqlite(dbapi_connection: object, _record: object) -> None:
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()

    async def initialize(self) -> None:
        if self.settings.social_auto_migrate:
            async with self.engine.begin() as connection:
                await connection.run_sync(SocialBase.metadata.create_all)

    async def schema_ready(self) -> bool:
        """Check the complete Phase 1 schema without changing the database."""
        async with self.engine.connect() as connection:
            tables = await connection.run_sync(
                lambda sync: set(inspect(sync).get_table_names())
            )
        return REQUIRED_SOCIAL_TABLES.issubset(tables)

    async def missing_tables(self) -> list[str]:
        """Return absent required tables for an actionable startup warning."""
        async with self.engine.connect() as connection:
            tables = await connection.run_sync(
                lambda sync: set(inspect(sync).get_table_names())
            )
        return sorted(REQUIRED_SOCIAL_TABLES - tables)

    async def close(self) -> None:
        await self.engine.dispose()

    @asynccontextmanager
    async def session(self, workspace_id: str | None = None) -> AsyncIterator[AsyncSession]:
        async with self.session_factory() as session:
            if workspace_id and self.database_url.startswith(("postgresql", "postgres")):
                # RLS policies read this transaction-local tenant identity.
                await session.execute(
                    text("select set_config('app.workspace_id', :workspace_id, true)"),
                    {"workspace_id": workspace_id},
                )
            yield session
