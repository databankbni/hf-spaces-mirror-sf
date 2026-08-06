# -*- coding: utf-8 -*-
"""
认证授权相关数据访问层
"""
from datetime import datetime
from typing import List, Optional, TYPE_CHECKING

import aiosqlite

from core.auth.schemas import User, UserWithAuth, Role, Permission, OperationLog
from core.auth.constants import PERMISSION_LABELS

if TYPE_CHECKING:
    from db.database import Database


class AuthRepository:
    """
    认证授权数据访问层
    持有 Database 引用，复用其常驻共享连接；写操作持有 Database 的写锁，
    多语句写操作（删除用户/角色）用显式 BEGIN IMMEDIATE ... COMMIT 保证原子性
    """
    def __init__(self, database: "Database"):
        self._database = database
        self._lock = database.write_lock

    async def _conn(self) -> aiosqlite.Connection:
        return await self._database.connect()

    @staticmethod
    def _row_to_user(row: aiosqlite.Row, roles: List[str] = None, permissions: List[str] = None) -> UserWithAuth:
        data = dict(row)
        data["is_active"] = bool(data.get("is_active", 1))
        data["is_superuser"] = bool(data.get("is_superuser", 0))
        data["roles"] = roles or []
        data["permissions"] = permissions or []
        return UserWithAuth(**data)

    async def get_user_by_username(self, username: str) -> Optional[UserWithAuth]:
        db = await self._conn()
        async with db.execute(
            "SELECT * FROM users WHERE username = ? LIMIT 1", (username,)
        ) as cursor:
            row = await cursor.fetchone()
            if not row:
                return None
            user_id = row["id"]
            roles = await self._get_user_roles(db, user_id)
            permissions = await self._get_user_permissions(db, user_id)
            return self._row_to_user(row, roles, permissions)

    async def get_user_by_id(self, user_id: int) -> Optional[UserWithAuth]:
        db = await self._conn()
        async with db.execute(
            "SELECT * FROM users WHERE id = ? LIMIT 1", (user_id,)
        ) as cursor:
            row = await cursor.fetchone()
            if not row:
                return None
            roles, permissions = await self._get_user_roles_and_permissions(db, user_id)
            return self._row_to_user(row, roles, permissions)

    async def _get_user_roles_and_permissions(
        self, db: aiosqlite.Connection, user_id: int
    ) -> tuple[List[str], List[str]]:
        """单次 JOIN 查询同时取回用户角色码与权限码（按首次出现顺序去重）。"""
        async with db.execute(
            """
            SELECT r.code AS role_code, p.code AS perm_code
            FROM user_roles ur
            JOIN roles r ON r.id = ur.role_id
            LEFT JOIN role_permissions rp ON rp.role_id = r.id
            LEFT JOIN permissions p ON p.id = rp.permission_id
            WHERE ur.user_id = ?
            """,
            (user_id,),
        ) as cursor:
            rows = await cursor.fetchall()
            roles = list(dict.fromkeys(row["role_code"] for row in rows))
            permissions = list(dict.fromkeys(
                row["perm_code"] for row in rows if row["perm_code"] is not None
            ))
            return roles, permissions

    async def _get_user_roles(self, db: aiosqlite.Connection, user_id: int) -> List[str]:
        async with db.execute(
            """
            SELECT r.code FROM roles r
            JOIN user_roles ur ON ur.role_id = r.id
            WHERE ur.user_id = ?
            """,
            (user_id,),
        ) as cursor:
            rows = await cursor.fetchall()
            return [row[0] for row in rows]

    async def _get_user_permissions(self, db: aiosqlite.Connection, user_id: int) -> List[str]:
        async with db.execute(
            """
            SELECT DISTINCT p.code FROM permissions p
            JOIN role_permissions rp ON rp.permission_id = p.id
            JOIN user_roles ur ON ur.role_id = rp.role_id
            WHERE ur.user_id = ?
            """,
            (user_id,),
        ) as cursor:
            rows = await cursor.fetchall()
            return [row[0] for row in rows]

    async def list_users(self) -> List[UserWithAuth]:
        db = await self._conn()
        async with db.execute("SELECT * FROM users ORDER BY id") as cursor:
            rows = await cursor.fetchall()
        # 一次性取回全部用户的角色与权限，在 Python 侧归并，避免 N+1 查询
        async with db.execute(
            """
            SELECT ur.user_id AS user_id, r.code AS role_code, p.code AS perm_code
            FROM user_roles ur
            JOIN roles r ON r.id = ur.role_id
            LEFT JOIN role_permissions rp ON rp.role_id = r.id
            LEFT JOIN permissions p ON p.id = rp.permission_id
            """
        ) as cursor:
            auth_rows = await cursor.fetchall()
        roles_by_user: dict = {}
        perms_by_user: dict = {}
        for auth_row in auth_rows:
            uid = auth_row["user_id"]
            user_roles = roles_by_user.setdefault(uid, [])
            if auth_row["role_code"] not in user_roles:
                user_roles.append(auth_row["role_code"])
            user_perms = perms_by_user.setdefault(uid, [])
            if auth_row["perm_code"] is not None and auth_row["perm_code"] not in user_perms:
                user_perms.append(auth_row["perm_code"])
        return [
            self._row_to_user(
                row,
                roles_by_user.get(row["id"], []),
                perms_by_user.get(row["id"], []),
            )
            for row in rows
        ]

    async def create_user(self, username: str, password_hash: str, is_active: bool = True,
                          is_superuser: bool = False) -> int:
        db = await self._conn()
        async with self._lock:
            now = datetime.now().isoformat()
            cursor = await db.execute(
                """
                INSERT INTO users (username, password_hash, is_active, is_superuser, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (username, password_hash, 1 if is_active else 0, 1 if is_superuser else 0, now, now),
            )
            return cursor.lastrowid

    async def update_user(self, user_id: int, **fields) -> bool:
        allowed = {"username", "password_hash", "is_active", "is_superuser"}
        updates = {k: v for k, v in fields.items() if k in allowed and v is not None}
        if not updates:
            return False
        if "is_active" in updates:
            updates["is_active"] = 1 if updates["is_active"] else 0
        if "is_superuser" in updates:
            updates["is_superuser"] = 1 if updates["is_superuser"] else 0
        updates["updated_at"] = datetime.now().isoformat()

        columns = ", ".join(f"{k} = ?" for k in updates.keys())
        values = list(updates.values()) + [user_id]

        db = await self._conn()
        async with self._lock:
            await db.execute(f"UPDATE users SET {columns} WHERE id = ?", values)
            return True

    async def delete_user(self, user_id: int) -> bool:
        db = await self._conn()
        async with self._lock:
            try:
                await db.execute("BEGIN IMMEDIATE")
                await db.execute("DELETE FROM users WHERE id = ?", (user_id,))
                await db.execute("DELETE FROM user_roles WHERE user_id = ?", (user_id,))
                await db.execute("COMMIT")
                return True
            except Exception:
                try:
                    await db.execute("ROLLBACK")
                except Exception:
                    pass  # BEGIN 失败时无事务可回滚
                return False

    async def create_role(self, code: str, name: str, description: str = "") -> int:
        db = await self._conn()
        async with self._lock:
            now = datetime.now().isoformat()
            cursor = await db.execute(
                "INSERT INTO roles (code, name, description, created_at) VALUES (?, ?, ?, ?)",
                (code, name, description, now),
            )
            return cursor.lastrowid

    async def get_role_by_code(self, code: str) -> Optional[Role]:
        db = await self._conn()
        async with db.execute(
            "SELECT * FROM roles WHERE code = ? LIMIT 1", (code,)
        ) as cursor:
            row = await cursor.fetchone()
            if row:
                return Role(**dict(row))
            return None

    async def get_role_by_id(self, role_id: int) -> Optional[Role]:
        db = await self._conn()
        async with db.execute(
            "SELECT * FROM roles WHERE id = ? LIMIT 1", (role_id,)
        ) as cursor:
            row = await cursor.fetchone()
            if row:
                return Role(**dict(row))
            return None

    async def list_roles(self) -> List[Role]:
        db = await self._conn()
        async with db.execute("SELECT * FROM roles ORDER BY id") as cursor:
            rows = await cursor.fetchall()
            return [Role(**dict(row)) for row in rows]

    async def delete_role(self, role_id: int) -> bool:
        db = await self._conn()
        async with self._lock:
            try:
                await db.execute("BEGIN IMMEDIATE")
                await db.execute("DELETE FROM roles WHERE id = ?", (role_id,))
                await db.execute("DELETE FROM user_roles WHERE role_id = ?", (role_id,))
                await db.execute("DELETE FROM role_permissions WHERE role_id = ?", (role_id,))
                await db.execute("COMMIT")
                return True
            except Exception:
                try:
                    await db.execute("ROLLBACK")
                except Exception:
                    pass  # BEGIN 失败时无事务可回滚
                return False

    async def create_permission(self, code: str, name: str = "", description: str = "") -> int:
        if not name:
            name = PERMISSION_LABELS.get(code, code)
        db = await self._conn()
        async with self._lock:
            now = datetime.now().isoformat()
            cursor = await db.execute(
                "INSERT INTO permissions (code, name, description, created_at) VALUES (?, ?, ?, ?)",
                (code, name, description, now),
            )
            return cursor.lastrowid

    async def get_permission_by_code(self, code: str) -> Optional[Permission]:
        db = await self._conn()
        async with db.execute(
            "SELECT * FROM permissions WHERE code = ? LIMIT 1", (code,)
        ) as cursor:
            row = await cursor.fetchone()
            if row:
                return Permission(**dict(row))
            return None

    async def list_permissions(self) -> List[Permission]:
        db = await self._conn()
        async with db.execute("SELECT * FROM permissions ORDER BY id") as cursor:
            rows = await cursor.fetchall()
            return [Permission(**dict(row)) for row in rows]

    async def assign_role_to_user(self, user_id: int, role_id: int) -> bool:
        db = await self._conn()
        async with self._lock:
            await db.execute(
                "INSERT OR IGNORE INTO user_roles (user_id, role_id) VALUES (?, ?)",
                (user_id, role_id),
            )
            return True

    async def assign_permission_to_role(self, role_id: int, permission_id: int) -> bool:
        db = await self._conn()
        async with self._lock:
            await db.execute(
                "INSERT OR IGNORE INTO role_permissions (role_id, permission_id) VALUES (?, ?)",
                (role_id, permission_id),
            )
            return True

    async def assign_permissions_to_role(self, role_id: int, permission_ids: List[int]) -> bool:
        """单事务批量为角色绑定权限（seed 初始化用），语义与逐条 assign_permission_to_role 一致"""
        if not permission_ids:
            return True
        db = await self._conn()
        async with self._lock:
            try:
                await db.execute("BEGIN IMMEDIATE")
                await db.executemany(
                    "INSERT OR IGNORE INTO role_permissions (role_id, permission_id) VALUES (?, ?)",
                    [(role_id, permission_id) for permission_id in permission_ids],
                )
                await db.execute("COMMIT")
                return True
            except Exception:
                try:
                    await db.execute("ROLLBACK")
                except Exception:
                    pass  # BEGIN 失败时无事务可回滚
                return False

    async def clear_user_roles(self, user_id: int) -> bool:
        db = await self._conn()
        async with self._lock:
            await db.execute("DELETE FROM user_roles WHERE user_id = ?", (user_id,))
            return True

    async def clear_role_permissions(self, role_id: int) -> bool:
        db = await self._conn()
        async with self._lock:
            await db.execute("DELETE FROM role_permissions WHERE role_id = ?", (role_id,))
            return True

    async def create_operation_log(self, log: OperationLog) -> int:
        db = await self._conn()
        async with self._lock:
            now = datetime.now().isoformat()
            cursor = await db.execute(
                """
                INSERT INTO operation_logs
                (user_id, username, action, method, path, query_params, client_ip, status_code, duration_ms, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    log.user_id,
                    log.username,
                    log.action,
                    log.method,
                    log.path,
                    log.query_params,
                    log.client_ip,
                    log.status_code,
                    log.duration_ms,
                    now,
                ),
            )
            return cursor.lastrowid

    async def list_operation_logs(self, limit: int = 100, offset: int = 0) -> List[OperationLog]:
        db = await self._conn()
        async with db.execute(
            "SELECT * FROM operation_logs ORDER BY id DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ) as cursor:
            rows = await cursor.fetchall()
            return [OperationLog(**dict(row)) for row in rows]
