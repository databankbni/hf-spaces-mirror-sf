# -*- coding: utf-8 -*-
"""
认证授权业务服务层
"""
import asyncio
from datetime import timedelta
from typing import List, Optional

from db.repositories.auth_repository import AuthRepository
from core.auth.schemas import (
    UserCreate,
    UserUpdate,
    UserWithAuth,
    Role,
    Permission,
    Token,
    OperationLog,
)
from core.auth.security import (
    verify_password,
    get_password_hash,
    create_access_token,
    create_refresh_token,
    decode_token,
)
from core.auth.constants import PERMISSION_LABELS


class AuthService:
    def __init__(self, repository: AuthRepository):
        self.repo = repository

    async def authenticate_user(self, username: str, password: str) -> Optional[UserWithAuth]:
        user = await self.repo.get_user_by_username(username)
        if not user or not user.password_hash:
            return None
        if not await asyncio.to_thread(verify_password, password, user.password_hash):
            return None
        return user

    async def login(self, username: str, password: str) -> Optional[Token]:
        user = await self.authenticate_user(username, password)
        if not user or not user.is_active:
            return None
        access_token = create_access_token(user.id, user.username)
        refresh_token = create_refresh_token(user.id, user.username)
        return Token(
            access_token=access_token,
            refresh_token=refresh_token,
            token_type="bearer",
            expires_in=30 * 60,
        )

    async def refresh_access_token(self, refresh_token: str) -> Optional[dict]:
        payload = decode_token(refresh_token)
        if not payload or payload.get("type") != "refresh":
            return None
        user_id = payload.get("user_id")
        username = payload.get("sub")
        if not user_id or not username:
            return None
        user = await self.repo.get_user_by_id(int(user_id))
        if not user or not user.is_active:
            return None
        new_access = create_access_token(user.id, user.username)
        return {
            "access_token": new_access,
            "token_type": "bearer",
            "expires_in": 30 * 60,
        }

    async def get_user_by_id(self, user_id: int) -> Optional[UserWithAuth]:
        return await self.repo.get_user_by_id(user_id)

    async def list_users(self) -> List[UserWithAuth]:
        return await self.repo.list_users()

    async def create_user(self, data: UserCreate) -> Optional[UserWithAuth]:
        existing = await self.repo.get_user_by_username(data.username)
        if existing:
            return None
        password_hash = await asyncio.to_thread(get_password_hash, data.password)
        user_id = await self.repo.create_user(
            username=data.username,
            password_hash=password_hash,
            is_active=data.is_active,
            is_superuser=data.is_superuser,
        )
        for role_id in data.role_ids:
            await self.repo.assign_role_to_user(user_id, role_id)
        return await self.repo.get_user_by_id(user_id)

    async def update_user(self, user_id: int, data: UserUpdate) -> Optional[UserWithAuth]:
        user = await self.repo.get_user_by_id(user_id)
        if not user:
            return None
        updates = {}
        if data.username is not None:
            updates["username"] = data.username
        if data.password is not None:
            updates["password_hash"] = await asyncio.to_thread(get_password_hash, data.password)
        if data.is_active is not None:
            updates["is_active"] = data.is_active
        if data.is_superuser is not None:
            updates["is_superuser"] = data.is_superuser
        if updates:
            await self.repo.update_user(user_id, **updates)
        if data.role_ids is not None:
            await self.repo.clear_user_roles(user_id)
            for role_id in data.role_ids:
                await self.repo.assign_role_to_user(user_id, role_id)
        return await self.repo.get_user_by_id(user_id)

    async def update_profile(
        self,
        user_id: int,
        current_password: str,
        new_username: Optional[str] = None,
        new_password: Optional[str] = None,
    ) -> tuple[Optional[UserWithAuth], Optional[str]]:
        """
        当前用户自助修改用户名/密码。
        返回 (user, error_message)；error_message 为 None 表示成功。
        """
        user = await self.repo.get_user_by_id(user_id)
        if not user or not user.password_hash:
            return None, "用户不存在"
        if not await asyncio.to_thread(verify_password, current_password, user.password_hash):
            return None, "当前密码错误"

        updates = {}
        if new_username is not None and new_username != user.username:
            existing = await self.repo.get_user_by_username(new_username)
            if existing:
                return None, "用户名已被占用"
            updates["username"] = new_username
        if new_password is not None and new_password != "":
            updates["password_hash"] = await asyncio.to_thread(get_password_hash, new_password)

        if updates:
            await self.repo.update_user(user_id, **updates)
            return await self.repo.get_user_by_id(user_id), None
        return user, None

    async def delete_user(self, user_id: int) -> bool:
        return await self.repo.delete_user(user_id)

    async def create_role(self, code: str, name: str, description: str = "",
                          permission_codes: Optional[List[str]] = None) -> Optional[Role]:
        existing = await self.repo.get_role_by_code(code)
        if existing:
            return None
        role_id = await self.repo.create_role(code, name, description)
        if permission_codes:
            for code in permission_codes:
                perm = await self.repo.get_permission_by_code(code)
                if perm and perm.id:
                    await self.repo.assign_permission_to_role(role_id, perm.id)
        return await self.repo.get_role_by_id(role_id)

    async def update_role_permissions(self, role_id: int, permission_codes: List[str]) -> bool:
        role = await self.repo.get_role_by_id(role_id)
        if not role:
            return False
        await self.repo.clear_role_permissions(role_id)
        for code in permission_codes:
            perm = await self.repo.get_permission_by_code(code)
            if perm and perm.id:
                await self.repo.assign_permission_to_role(role_id, perm.id)
        return True

    async def delete_role(self, role_id: int) -> bool:
        return await self.repo.delete_role(role_id)

    async def list_roles(self) -> List[Role]:
        return await self.repo.list_roles()

    async def list_permissions(self) -> List[Permission]:
        return await self.repo.list_permissions()

    async def ensure_permissions(self) -> None:
        """初始化内置权限，幂等。"""
        for code in PERMISSION_LABELS:
            existing = await self.repo.get_permission_by_code(code)
            if not existing:
                await self.repo.create_permission(code, PERMISSION_LABELS[code])


async def create_operation_log(repo: AuthRepository, **kwargs) -> None:
    """辅助函数：异步写入操作日志（通常由中间件调用）。"""
    log = OperationLog(**kwargs)
    await repo.create_operation_log(log)
