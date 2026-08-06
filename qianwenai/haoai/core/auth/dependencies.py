# -*- coding: utf-8 -*-
"""
FastAPI 依赖：JWT 认证与 RBAC 权限检查
"""
from typing import Optional

from fastapi import Depends, HTTPException, status, Request
from fastapi.security import OAuth2PasswordBearer

from db.database import get_database
from db.repositories.auth_repository import AuthRepository
from core.auth.schemas import UserWithAuth
from core.auth.security import decode_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)


credentials_exception = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="无法验证凭据",
    headers={"WWW-Authenticate": "Bearer"},
)


def _get_auth_repo() -> AuthRepository:
    return get_database().auth_repository


def _extract_token(request: Request, bearer_token: Optional[str]) -> Optional[str]:
    if bearer_token:
        return bearer_token
    return request.cookies.get("access_token")


async def _fetch_user(token: Optional[str], request: Request) -> Optional[UserWithAuth]:
    if not token:
        return None
    payload = decode_token(token)
    if not payload or payload.get("type") != "access":
        return None
    user_id = payload.get("user_id")
    if not user_id:
        return None
    repo = _get_auth_repo()
    user = await repo.get_user_by_id(int(user_id))
    if user:
        request.state.user = user
    return user


async def get_current_user_optional(
    request: Request,
    token: Optional[str] = Depends(oauth2_scheme),
) -> Optional[UserWithAuth]:
    return await _fetch_user(_extract_token(request, token), request)


async def get_current_user_from_cookie(request: Request) -> Optional[UserWithAuth]:
    """直接根据请求 Cookie 解析用户，供非依赖注入场景使用。"""
    token = request.cookies.get("access_token")
    return await _fetch_user(token, request)


async def get_current_user(
    request: Request,
    token: Optional[str] = Depends(oauth2_scheme),
) -> UserWithAuth:
    user = await _fetch_user(_extract_token(request, token), request)
    if not user or not user.is_active:
        raise credentials_exception
    return user


async def require_active_user(
    user: UserWithAuth = Depends(get_current_user),
) -> UserWithAuth:
    if not user.is_active:
        raise credentials_exception
    return user


async def require_web_user(
    request: Request,
    token: Optional[str] = Depends(oauth2_scheme),
) -> UserWithAuth:
    user = await _fetch_user(_extract_token(request, token), request)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_307_TEMPORARY_REDIRECT,
            detail="需要登录",
            headers={"Location": "/login"},
        )
    return user


class RequirePermission:
    def __init__(self, permission_code: str):
        self.permission_code = permission_code

    async def __call__(self, user: UserWithAuth = Depends(get_current_user)) -> UserWithAuth:
        if not user.has_permission(self.permission_code):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"缺少权限: {self.permission_code}",
            )
        return user


class RequireRole:
    def __init__(self, role_code: str):
        self.role_code = role_code

    async def __call__(self, user: UserWithAuth = Depends(get_current_user)) -> UserWithAuth:
        if not user.has_role(self.role_code):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"缺少角色: {self.role_code}",
            )
        return user


async def require_admin(user: UserWithAuth = Depends(get_current_user)) -> UserWithAuth:
    if not user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="需要管理员权限",
        )
    return user
