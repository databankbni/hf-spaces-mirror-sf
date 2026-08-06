# -*- coding: utf-8 -*-
"""
Proxy Repository - Data Access Layer for Proxy Operations
"""
from datetime import datetime, timedelta
from typing import List, Optional, Tuple, TYPE_CHECKING

import aiosqlite

from core.models import Proxy

if TYPE_CHECKING:
    from db.database import Database

# 插入列清单（add_proxy / add_proxies_batch 共用）
_INSERT_COLUMNS = """
    (ip, port, protocol, name, region, country, city, anonymity,
     speed, fail_count, success_count, score, source,
     is_active, last_check_time, last_success_time, updated_at,
     username, password, uuid, cipher, network, sni, dedup_key, verifydata)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""

# 更新语句（update_proxy / update_proxies_batch 共用）
_UPDATE_SQL = """
    UPDATE proxies SET
        protocol = ?, name = ?, region = ?, country = ?, city = ?,
        anonymity = ?, speed = ?, fail_count = ?,
        success_count = ?, score = ?, is_active = ?,
        last_check_time = ?, last_success_time = ?,
        updated_at = ?, username = ?, password = ?, uuid = ?, cipher = ?, network = ?, sni = ?, dedup_key = ?, verifydata = ?
    WHERE ip = ? AND port = ? AND protocol = ?
"""


class ProxyRepository:
    """
    代理数据访问层
    持有 Database 引用，复用其常驻共享连接；所有写操作持有
    Database 的写锁，多语句事务用显式 BEGIN IMMEDIATE ... COMMIT 控制
    """
    def __init__(self, database: "Database"):
        self._database = database
        self._lock = database.write_lock

    async def _conn(self) -> aiosqlite.Connection:
        return await self._database.connect()

    @staticmethod
    def _row_to_proxy(row: aiosqlite.Row) -> Proxy:
        data = dict(row)
        # 处理 NULL 值，datetime 字段保持 None
        for key in data:
            if data[key] is None:
                # 保持 datetime 字段为 None
                if key not in ['last_check_time', 'last_success_time', 'created_at', 'updated_at']:
                    data[key] = ""
        data['score'] = int(data['score'])
        # verifydata 默认为空字符串
        if 'verifydata' not in data or data.get('verifydata') is None:
            data['verifydata'] = ""
        return Proxy(**data)

    @staticmethod
    def _set_dedup_key(proxy: Proxy, enable_dedup: bool) -> None:
        """根据去重设置生成 dedup_key（原 add_proxy 的内联逻辑）"""
        if enable_dedup:
            # 启用去重：使用IP+端口+协议+用户名作为唯一标识（不含密码）
            import hashlib
            key_data = f"{proxy.ip}:{proxy.port}:{proxy.protocol}:{proxy.username}"
            proxy.dedup_key = hashlib.md5(key_data.encode()).hexdigest()
        else:
            # 禁用去重：使用时间戳+随机数确保唯一性
            import time
            import random
            timestamp = str(int(time.time() * 1000000))  # 微秒级时间戳
            random_suffix = str(random.randint(1000, 9999))
            proxy.dedup_key = f"{timestamp}_{random_suffix}"

    @staticmethod
    def _insert_params(proxy: Proxy, now: str) -> tuple:
        return (
            proxy.ip, proxy.port, proxy.protocol, proxy.name, proxy.region,
            proxy.country, proxy.city, proxy.anonymity, proxy.speed,
            proxy.fail_count, proxy.success_count, proxy.score,
            proxy.source, 0,  # 新代理默认为非活跃状态，等待验证
            proxy.last_check_time.isoformat() if proxy.last_check_time else None,
            proxy.last_success_time.isoformat() if proxy.last_success_time else None,
            now, proxy.username, proxy.password, proxy.uuid, proxy.cipher, proxy.network, proxy.sni, proxy.dedup_key, proxy.verifydata
        )

    @staticmethod
    def _update_params(proxy: Proxy, now: str) -> tuple:
        return (
            proxy.protocol, proxy.name, proxy.region, proxy.country, proxy.city,
            proxy.anonymity, proxy.speed, proxy.fail_count,
            proxy.success_count, proxy.score,
            1 if proxy.is_active else 0,
            proxy.last_check_time.isoformat() if proxy.last_check_time else now,
            proxy.last_success_time.isoformat() if proxy.last_success_time else None,
            now, proxy.username, proxy.password, proxy.uuid, proxy.cipher, proxy.network, proxy.sni, proxy.dedup_key, proxy.verifydata,
            proxy.ip, proxy.port, proxy.protocol
        )

    async def add_proxy(self, proxy: Proxy, enable_dedup: bool = True) -> bool:
        now = datetime.now().isoformat()
        self._set_dedup_key(proxy, enable_dedup)

        if enable_dedup:
            # 启用去重：使用INSERT OR IGNORE，重复时跳过不替换
            sql = "INSERT OR IGNORE INTO proxies" + _INSERT_COLUMNS
        else:
            # 禁用去重：使用普通INSERT
            sql = "INSERT INTO proxies" + _INSERT_COLUMNS

        db = await self._conn()
        async with self._lock:
            try:
                cursor = await db.execute(sql, self._insert_params(proxy, now))
                # 返回是否实际插入了新记录（用于统计去重跳过的数量）
                return cursor.rowcount > 0
            except Exception as e:
                print(f"添加代理失败: {e}")
                return False

    async def add_proxies_batch(self, proxies: List[Proxy], enable_dedup: bool = True) -> int:
        """
        单事务批量插入代理（executemany），返回实际插入的行数
        去重语义与 add_proxy 完全一致：启用去重时按 dedup_key 唯一约束
        INSERT OR IGNORE 跳过重复；禁用时为每条生成唯一 dedup_key 直接插入
        """
        if not proxies:
            return 0

        now = datetime.now().isoformat()
        rows = []
        for proxy in proxies:
            self._set_dedup_key(proxy, enable_dedup)
            rows.append(self._insert_params(proxy, now))

        verb = "INSERT OR IGNORE" if enable_dedup else "INSERT"
        sql = f"{verb} INTO proxies" + _INSERT_COLUMNS

        db = await self._conn()
        async with self._lock:
            try:
                await db.execute("BEGIN IMMEDIATE")
                cursor = await db.executemany(sql, rows)
                await db.execute("COMMIT")
                return cursor.rowcount
            except Exception as e:
                try:
                    await db.execute("ROLLBACK")
                except Exception:
                    pass  # BEGIN 失败时无事务可回滚
                print(f"批量添加代理失败: {e}")
                return 0

    async def add_proxy_no_dedup(self, proxy: Proxy) -> bool:
        """添加代理，不进行去重处理"""
        return await self.add_proxy(proxy, enable_dedup=False)

    async def update_proxy(self, proxy: Proxy) -> bool:
        now = datetime.now().isoformat()
        db = await self._conn()
        async with self._lock:
            try:
                await db.execute(_UPDATE_SQL, self._update_params(proxy, now))
                return True
            except Exception:
                return False

    async def update_proxies_batch(self, proxies: List[Proxy]) -> int:
        """
        单事务批量更新代理（executemany），返回实际更新的行数
        更新字段与 update_proxy 完全一致（验证结果回写用）
        """
        if not proxies:
            return 0

        now = datetime.now().isoformat()
        rows = [self._update_params(proxy, now) for proxy in proxies]

        db = await self._conn()
        async with self._lock:
            try:
                await db.execute("BEGIN IMMEDIATE")
                cursor = await db.executemany(_UPDATE_SQL, rows)
                await db.execute("COMMIT")
                return cursor.rowcount
            except Exception as e:
                try:
                    await db.execute("ROLLBACK")
                except Exception:
                    pass  # BEGIN 失败时无事务可回滚
                print(f"批量更新代理失败: {e}")
                return 0

    async def delete_proxy(self, ip: str, port: int, protocol: str = "") -> bool:
        db = await self._conn()
        async with self._lock:
            if protocol:
                await db.execute(
                    "DELETE FROM proxies WHERE ip = ? AND port = ? AND protocol = ?",
                    (ip, port, protocol)
                )
            else:
                await db.execute("DELETE FROM proxies WHERE ip = ? AND port = ?", (ip, port))
            return True

    async def delete_all_proxies(self) -> int:
        db = await self._conn()
        async with self._lock:
            cursor = await db.execute("DELETE FROM proxies")
            return cursor.rowcount

    async def delete_inactive_proxies(self) -> int:
        """删除所有不活跃代理，返回删除数量"""
        db = await self._conn()
        async with self._lock:
            cursor = await db.execute("DELETE FROM proxies WHERE is_active = 0")
            return cursor.rowcount

    async def get_all_proxies(
        self,
        skip: int = 0,
        limit: int = 100,
        is_active: Optional[bool] = None,
        country: Optional[str] = None,
        source: Optional[str] = None,
        name: Optional[str] = None,
        protocol: Optional[str] = None,
        sort_by: Optional[str] = None,
        sort_order: Optional[str] = "desc",
        speed_min: Optional[float] = None,
        speed_max: Optional[float] = None,
        max_age_minutes: Optional[int] = None
    ) -> Tuple[List[Proxy], int]:
        where_clauses = []
        params = []

        if is_active is not None:
            where_clauses.append("is_active = ?")
            params.append(1 if is_active else 0)
        if max_age_minutes is not None:
            # 只保留最近 N 分钟内验证过的代理（NULL last_check_time 自然被排除）
            where_clauses.append("last_check_time >= ?")
            params.append((datetime.now() - timedelta(minutes=max_age_minutes)).isoformat())
        if country:
            where_clauses.append("country = ?")
            params.append(country)
        if source:
            where_clauses.append("source = ?")
            params.append(source)
        if name:
            where_clauses.append("name LIKE ?")
            params.append(f"%{name}%")
        if protocol:
            where_clauses.append("protocol = ?")
            params.append(protocol)
        if speed_min is not None:
            where_clauses.append("speed >= ?")
            params.append(speed_min)
        if speed_max is not None:
            where_clauses.append("speed <= ?")
            params.append(speed_max)

        where_sql = " AND ".join(where_clauses) if where_clauses else "1=1"

        # Validate sort column to prevent SQL injection
        allowed_columns = {
            "score", "ip", "port", "protocol", "country", "city",
            "last_check_time", "is_active", "name", "speed"
        }
        order_col = "score"
        if sort_by in allowed_columns:
            order_col = sort_by
        order_dir = "DESC" if sort_order and sort_order.lower() == "desc" else "ASC"

        db = await self._conn()

        count_sql = f"SELECT COUNT(*) FROM proxies WHERE {where_sql}"
        async with db.execute(count_sql, params) as cursor:
            total = (await cursor.fetchone())[0]

        sql = f"""
            SELECT * FROM proxies
            WHERE {where_sql}
            ORDER BY {order_col} {order_dir}, last_check_time DESC
            LIMIT ? OFFSET ?
        """
        async with db.execute(sql, params + [limit, skip]) as cursor:
            rows = await cursor.fetchall()
        return [self._row_to_proxy(row) for row in rows], total

    async def get_random_active(self, limit: int = 10) -> List[Proxy]:
        db = await self._conn()
        async with db.execute("""
            SELECT * FROM proxies
            WHERE is_active = 1 AND score >= 50
            ORDER BY RANDOM()
            LIMIT ?
        """, (limit,)) as cursor:
            rows = await cursor.fetchall()
            return [self._row_to_proxy(row) for row in rows]

    async def get_verified_proxies(self, limit: int = 10) -> List[Proxy]:
        db = await self._conn()
        async with db.execute("""
            SELECT * FROM proxies
            WHERE is_active = 1 AND score >= 60
            ORDER BY score DESC, last_success_time DESC
            LIMIT ?
        """, (limit,)) as cursor:
            rows = await cursor.fetchall()
            return [self._row_to_proxy(row) for row in rows]

    async def get_all_verified_proxies(self) -> List[Proxy]:
        db = await self._conn()
        async with db.execute("""
            SELECT * FROM proxies
            WHERE is_active = 1 AND score >= 60
            ORDER BY score DESC, last_success_time DESC
        """) as cursor:
            rows = await cursor.fetchall()
            return [self._row_to_proxy(row) for row in rows]

    async def get_active_proxies(self, limit: int = 10000) -> List[Proxy]:
        """获取所有活跃代理用于定时重验"""
        db = await self._conn()
        async with db.execute("""
            SELECT * FROM proxies
            WHERE is_active = 1
            ORDER BY last_check_time ASC
            LIMIT ?
        """, (limit,)) as cursor:
            rows = await cursor.fetchall()
            return [self._row_to_proxy(row) for row in rows]

    async def get_proxies_for_validation(self, limit: int = 100) -> List[Proxy]:
        """
        获取待验证的代理（仅不活跃代理）
        优先返回从未检查过的新代理，然后按检查时间升序返回
        """
        db = await self._conn()
        async with db.execute("""
            SELECT * FROM proxies
            WHERE is_active = 0
            ORDER BY
                CASE WHEN last_check_time IS NULL THEN 0 ELSE 1 END,
                last_check_time ASC
            LIMIT ?
        """, (limit,)) as cursor:
            rows = await cursor.fetchall()
            return [self._row_to_proxy(row) for row in rows]

    async def get_stale_active_proxies(self, stale_minutes: int, limit: int = 1000) -> List[Proxy]:
        """
        获取超过 stale_minutes 分钟未复查的活跃代理（用于高频重验）
        按检查时间升序，最久未检查的优先
        """
        threshold = (datetime.now() - timedelta(minutes=stale_minutes)).isoformat()
        db = await self._conn()
        async with db.execute("""
            SELECT * FROM proxies
            WHERE is_active = 1
              AND (last_check_time IS NULL OR last_check_time < ?)
            ORDER BY last_check_time ASC
            LIMIT ?
        """, (threshold, limit)) as cursor:
            rows = await cursor.fetchall()
            return [self._row_to_proxy(row) for row in rows]

    async def get_all_proxies_for_validation(self) -> List[Proxy]:
        """获取所有代理用于全量验证"""
        db = await self._conn()
        async with db.execute("""
            SELECT * FROM proxies
            ORDER BY is_active DESC, last_check_time ASC
        """) as cursor:
            rows = await cursor.fetchall()
            return [self._row_to_proxy(row) for row in rows]

    async def add_stability_checks_batch(self, entries: List[Tuple[int, str, int]]) -> int:
        """
        单事务批量写入稳定性检查历史（executemany），返回实际插入的行数
        entries 元素为 (proxy_id, check_time, success)，success 1=严格校验通过 0=失败
        """
        if not entries:
            return 0

        db = await self._conn()
        async with self._lock:
            try:
                await db.execute("BEGIN IMMEDIATE")
                cursor = await db.executemany(
                    "INSERT INTO proxy_stability_checks (proxy_id, check_time, success) VALUES (?, ?, ?)",
                    entries
                )
                await db.execute("COMMIT")
                return cursor.rowcount
            except Exception as e:
                try:
                    await db.execute("ROLLBACK")
                except Exception:
                    pass  # BEGIN 失败时无事务可回滚
                print(f"批量写入稳定性检查历史失败: {e}")
                return 0

    async def prune_stability_checks(self, older_than: str) -> int:
        """删除 check_time 早于 older_than（ISO串）的稳定性检查历史，返回删除行数"""
        db = await self._conn()
        async with self._lock:
            cursor = await db.execute(
                "DELETE FROM proxy_stability_checks WHERE check_time < ?",
                (older_than,)
            )
            return cursor.rowcount

    async def get_stable_proxies(
        self,
        window_seconds: int,
        min_checks: int,
        limit: int,
        protocol: str = "socks5"
    ) -> List[Proxy]:
        """
        获取持续稳定的代理：最近 window_seconds 秒内被验证不少于 min_checks 次
        且全部严格通过（历史表 success 全为 1）。
        窗口内有记录即视为"连续"，fails=0 即"全部通过"；按评分降序返回
        """
        threshold = (datetime.now() - timedelta(seconds=window_seconds)).isoformat()
        db = await self._conn()
        async with db.execute("""
            SELECT p.* FROM proxies p
            JOIN (
                SELECT proxy_id, COUNT(*) AS n,
                       SUM(CASE WHEN success = 0 THEN 1 ELSE 0 END) AS fails
                FROM proxy_stability_checks
                WHERE check_time >= ?
                GROUP BY proxy_id
                HAVING n >= ? AND fails = 0
            ) s ON s.proxy_id = p.id
            WHERE p.is_active = 1 AND p.protocol = ?
            ORDER BY p.score DESC
            LIMIT ?
        """, (threshold, min_checks, protocol, limit)) as cursor:
            rows = await cursor.fetchall()
            return [self._row_to_proxy(row) for row in rows]

    async def get_stability_pass_rates(self, window_seconds: int) -> dict:
        """
        获取最近 window_seconds 秒内各代理的稳定性检查统计
        返回 {proxy_id: (checks, passes)}，供候选代理按历史通过率排序
        """
        threshold = (datetime.now() - timedelta(seconds=window_seconds)).isoformat()
        db = await self._conn()
        async with db.execute("""
            SELECT proxy_id, COUNT(*) AS n, SUM(success) AS ok
            FROM proxy_stability_checks
            WHERE check_time >= ?
            GROUP BY proxy_id
        """, (threshold,)) as cursor:
            rows = await cursor.fetchall()
            return {row["proxy_id"]: (row["n"], row["ok"]) for row in rows}

    async def get_unresolved_geo_ips(self, limit: int) -> List[str]:
        """获取尚未解析归属地的去重 IP 列表（country 为空）"""
        db = await self._conn()
        async with db.execute("""
            SELECT DISTINCT ip FROM proxies
            WHERE (country IS NULL OR country = '') AND ip != ''
            LIMIT ?
        """, (limit,)) as cursor:
            rows = await cursor.fetchall()
            return [row["ip"] for row in rows]

    async def update_geo_by_ip(self, entries: List[Tuple[str, str, str, str]]) -> int:
        """
        单事务批量回填归属地，entries 元素为 (country, region, city, ip)
        同一 IP 可能对应多条代理记录（不同端口），一次 UPDATE 全部覆盖
        """
        if not entries:
            return 0

        db = await self._conn()
        async with self._lock:
            try:
                await db.execute("BEGIN IMMEDIATE")
                cursor = await db.executemany("""
                    UPDATE proxies SET country = ?, region = ?, city = ?
                    WHERE ip = ?
                """, entries)
                await db.execute("COMMIT")
                return cursor.rowcount
            except Exception as e:
                try:
                    await db.execute("ROLLBACK")
                except Exception:
                    pass  # BEGIN 失败时无事务可回滚
                print(f"批量回填代理归属地失败: {e}")
                return 0

    async def deactivate_low_score(self, min_score: int = 30) -> int:
        db = await self._conn()
        async with self._lock:
            cursor = await db.execute("""
                UPDATE proxies SET is_active = 0
                WHERE score < ? AND is_active = 1
            """, (min_score,))
            return cursor.rowcount

    async def get_stats(self) -> dict:
        db = await self._conn()

        total = await db.execute("SELECT COUNT(*) FROM proxies")
        total_count = (await total.fetchone())[0]

        active = await db.execute("SELECT COUNT(*) FROM proxies WHERE is_active = 1")
        active_count = (await active.fetchone())[0]
        inactive_count = total_count - active_count

        country_rows = await db.execute("""
            SELECT country, COUNT(*) as cnt FROM proxies
            WHERE country != '' GROUP BY country ORDER BY cnt DESC LIMIT 10
        """)
        by_country = {row[0]: row[1] for row in await country_rows.fetchall()}

        source_rows = await db.execute("""
            SELECT source, COUNT(*) as cnt FROM proxies
            WHERE source != '' GROUP BY source ORDER BY cnt DESC
        """)
        by_source = {row[0]: row[1] for row in await source_rows.fetchall()}

        protocol_rows = await db.execute("""
            SELECT protocol, COUNT(*) as cnt FROM proxies GROUP BY protocol
        """)
        by_protocol = {row[0]: row[1] for row in await protocol_rows.fetchall()}

        return {
            "total": total_count,
            "active": active_count,
            "inactive": inactive_count,
            "by_country": by_country,
            "by_source": by_source,
            "by_protocol": by_protocol
        }
