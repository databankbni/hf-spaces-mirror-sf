# -*- coding: utf-8 -*-
"""
Proxy List Repository - Data Access Layer for Proxy List Source Operations
"""
from datetime import datetime
from typing import List, TYPE_CHECKING

import aiosqlite

from core.models import ProxyListSource

if TYPE_CHECKING:
    from db.database import Database


class ProxyListRepository:
    """
    代理列表源数据访问层
    持有 Database 引用，复用其常驻共享连接；写操作持有 Database 的写锁
    """
    def __init__(self, database: "Database"):
        self._database = database
        self._lock = database.write_lock

    async def _conn(self) -> aiosqlite.Connection:
        return await self._database.connect()

    async def add(self, source: ProxyListSource) -> bool:
        db = await self._conn()
        async with self._lock:
            try:
                now = datetime.now().isoformat()
                await db.execute("""
                    INSERT INTO proxy_list_sources (url, name, enabled, dedup_enabled, protocol, interval, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    source.url, source.name,
                    1 if source.enabled else 0,
                    1 if source.dedup_enabled else 0,
                    source.protocol,
                    source.interval,
                    now, now
                ))
                return True
            except Exception:
                return False

    async def update(self, source: ProxyListSource) -> bool:
        db = await self._conn()
        async with self._lock:
            try:
                now = datetime.now().isoformat()
                await db.execute("""
                    UPDATE proxy_list_sources
                    SET name = ?, enabled = ?, dedup_enabled = ?, protocol = ?, interval = ?, updated_at = ?
                    WHERE id = ?
                """, (
                    source.name,
                    1 if source.enabled else 0,
                    1 if source.dedup_enabled else 0,
                    source.protocol,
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
            await db.execute("DELETE FROM proxy_list_sources WHERE id = ?", (source_id,))
            return True

    async def get_all(self) -> List[ProxyListSource]:
        db = await self._conn()
        async with db.execute("SELECT * FROM proxy_list_sources ORDER BY id") as cursor:
            rows = await cursor.fetchall()
            return [ProxyListSource(**dict(row)) for row in rows]

    async def get_enabled(self) -> List[ProxyListSource]:
        db = await self._conn()
        async with db.execute("SELECT * FROM proxy_list_sources WHERE enabled = 1 ORDER BY id") as cursor:
            rows = await cursor.fetchall()
            return [ProxyListSource(**dict(row)) for row in rows]

    async def update_last_update(self, source_id: int) -> bool:
        db = await self._conn()
        async with self._lock:
            now = datetime.now().isoformat()
            await db.execute(
                "UPDATE proxy_list_sources SET last_update = ? WHERE id = ?",
                (now, source_id)
            )
            return True
