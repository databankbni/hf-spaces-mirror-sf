# -*- coding: utf-8 -*-
"""
认证授权 API 路由
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status, Query
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.responses import JSONResponse

from config import JWT_ACCESS_TOKEN_EXPIRE_MINUTES
from db.database import get_database
from core.auth.schemas import (
    UserCreate,
    UserUpdate,
    UserWithAuth,
    Role,
    Permission,
    Token,
    RefreshToken,
    OperationLog,
)
from core.auth.service import AuthService
from core.auth.dependencies import (
    get_current_user,
    require_active_user,
    require_admin,
    RequirePermission,
)

router = APIRouter(prefix="/auth", tags=["Auth"])


def get_auth_service() -> AuthService:
    return AuthService(get_database().auth_repository)


ACCESS_TOKEN_MAX_AGE = int(JWT_ACCESS_TOKEN_EXPIRE_MINUTES) * 60


@router.post("/login", response_model=Token)
async def login(form_data: OAuth2PasswordRequestForm = Depends()):
    service = get_auth_service()
    token = await service.login(form_data.username, form_data.password)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
            headers={"WWW-Authenticate": "Bearer"},
        )
    response = JSONResponse(content=token.model_dump())
    response.set_cookie(
        key="access_token",
        value=token.access_token,
        httponly=True,
        samesite="lax",
        max_age=ACCESS_TOKEN_MAX_AGE,
        path="/",
    )
    return response


@router.post("/refresh")
async def refresh_token(data: RefreshToken):
    service = get_auth_service()
    result = await service.refresh_access_token(data.refresh_token)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token 无效或已过期",
        )
    return result


@router.post("/logout")
async def logout():
    response = JSONResponse(content={"status": "success", "message": "已登出"})
    response.delete_cookie(key="access_token", path="/")
    return response


@router.get("/me", response_model=UserWithAuth)
async def me(user: UserWithAuth = Depends(require_active_user)):
    return user


# ---------- 用户管理 ----------

@router.get("/users", response_model=list)
async def list_users(
    _: UserWithAuth = Depends(RequirePermission("user:manage"))
):
    service = get_auth_service()
    return await service.list_users()


@router.post("/users", response_model=UserWithAuth)
async def create_user(
    data: UserCreate,
    _: UserWithAuth = Depends(RequirePermission("user:manage"))
):
    service = get_auth_service()
    user = await service.create_user(data)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="用户名已存在",
        )
    return user


@router.get("/users/{user_id}", response_model=UserWithAuth)
async def get_user(
    user_id: int,
    _: UserWithAuth = Depends(RequirePermission("user:manage"))
):
    service = get_auth_service()
    user = await service.get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="用户不存在")
    return user


@router.put("/users/{user_id}", response_model=UserWithAuth)
async def update_user(
    user_id: int,
    data: UserUpdate,
    _: UserWithAuth = Depends(RequirePermission("user:manage"))
):
    service = get_auth_service()
    user = await service.update_user(user_id, data)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="用户不存在")
    return user


@router.delete("/users/{user_id}")
async def delete_user(
    user_id: int,
    current: UserWithAuth = Depends(require_admin)
):
    if user_id == current.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="不能删除当前登录的管理员账号",
        )
    service = get_auth_service()
    success = await service.delete_user(user_id)
    if not success:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="用户不存在")
    return {"status": "success", "message": "用户已删除"}


# ---------- 角色管理 ----------

@router.get("/roles", response_model=list)
async def list_roles(
    _: UserWithAuth = Depends(RequirePermission("role:manage"))
):
    service = get_auth_service()
    return await service.list_roles()


@router.post("/roles", response_model=Role)
async def create_role(
    code: str,
    name: str,
    description: str = "",
    permission_codes: Optional[list] = None,
    _: UserWithAuth = Depends(RequirePermission("role:manage"))
):
    service = get_auth_service()
    role = await service.create_role(code, name, description, permission_codes or [])
    if not role:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="角色编码已存在")
    return role


@router.put("/roles/{role_id}/permissions")
async def update_role_permissions(
    role_id: int,
    permission_codes: list,
    _: UserWithAuth = Depends(RequirePermission("role:manage"))
):
    service = get_auth_service()
    success = await service.update_role_permissions(role_id, permission_codes)
    if not success:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="角色不存在")
    return {"status": "success", "message": "角色权限已更新"}


@router.delete("/roles/{role_id}")
async def delete_role(
    role_id: int,
    _: UserWithAuth = Depends(RequirePermission("role:manage"))
):
    service = get_auth_service()
    success = await service.delete_role(role_id)
    if not success:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="角色不存在")
    return {"status": "success", "message": "角色已删除"}


# ---------- 权限管理 ----------

@router.get("/permissions", response_model=list)
async def list_permissions(
    _: UserWithAuth = Depends(RequirePermission("role:manage"))
):
    service = get_auth_service()
    return await service.list_permissions()


# ---------- 操作日志 ----------

@router.get("/logs", response_model=list)
async def list_logs(
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    _: UserWithAuth = Depends(RequirePermission("log:read"))
):
    repo = get_database().auth_repository
    return await repo.list_operation_logs(limit=limit, offset=offset)
