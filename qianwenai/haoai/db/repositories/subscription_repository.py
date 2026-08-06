# -*- coding: utf-8 -*-
"""
Subscription Repository - Data Access Layer for Subscription Operations
"""
from datetime import datetime
from typing import List, TYPE_CHECKING

import aiosqlite

from core.models import SubscriptionSource, ValidationConfig

if TYPE_CHECKING:
    from db.database import Database


class SubscriptionRepository:
    """
    订阅源数据访问层
    持有 Database 引用，复用其常驻共享连接；写操作持有 Database 的写锁
    """
    def __init__(self, database: "Database"):
        self._database = database
        self._lock = database.write_lock

    async def _conn(self) -> aiosqlite.Connection:
        return await self._database.connect()

    async def add(self, source: SubscriptionSource) -> bool:
        db = await self._conn()
        async with self._lock:
            try:
                now = datetime.now().isoformat()
                await db.execute("""
                    INSERT INTO subscription_sources (url, name, enabled, dedup_enabled, interval, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    source.url, source.name,
                    1 if source.enabled else 0,
                    1 if source.dedup_enabled else 0,
                    source.interval, now, now
                ))
                return True
            except Exception:
                return False

    async def update(self, source: SubscriptionSource) -> bool:
        db = await self._conn()
        async with self._lock:
            try:
                now = datetime.now().isoformat()
                await db.execute("""
                    UPDATE subscription_sources
                    SET name = ?, enabled = ?, dedup_enabled = ?, interval = ?, updated_at = ?
                    WHERE id = ?
                """, (
                    source.name,
                    1 if source.enabled else 0,
                    1 if source.dedup_enabled else 0,
                    source.interval,
                    now,
                    source.id
                ))
                return True
            except Exception:
                return False

    async def delete(self, source_id: int) -> bool:
        db = await self._conn()
        async with self._lock:
            await db.execute("DELETE FROM subscription_sources WHERE id = ?", (source_id,))
            return True

    async def get_all(self) -> List[SubscriptionSource]:
        db = await self._conn()
        async with db.execute("SELECT * FROM subscription_sources ORDER BY id") as cursor:
            rows = await cursor.fetchall()
            return [SubscriptionSource(**dict(row)) for row in rows]

    async def get_enabled(self) -> List[SubscriptionSource]:
        db = await self._conn()
        async with db.execute("SELECT * FROM subscription_sources WHERE enabled = 1 ORDER BY id") as cursor:
            rows = await cursor.fetchall()
            return [SubscriptionSource(**dict(row)) for row in rows]

    async def update_last_update(self, source_id: int) -> bool:
        db = await self._conn()
        async with self._lock:
            now = datetime.now().isoformat()
            await db.execute(
                "UPDATE subscription_sources SET last_update = ? WHERE id = ?",
                (now, source_id)
            )
            return True

    async def get_validation_config(self) -> ValidationConfig:
        db = await self._conn()
        async with db.execute("SELECT * FROM validation_config WHERE id = 1") as cursor:
            row = await cursor.fetchone()
            if row:
                return ValidationConfig(**dict(row))
            return ValidationConfig()

    async def update_validation_config(self, enabled: bool, interval: int) -> bool:
        db = await self._conn()
        async with self._lock:
            try:
                now = datetime.now().isoformat()
                await db.execute("""
                    UPDATE validation_config
                    SET enabled = ?, interval = ?, last_validation = ?
                    WHERE id = 1
                """, (
                    1 if enabled else 0,
                    interval,
                    now
                ))
                return True
            except Exception:
                return False
