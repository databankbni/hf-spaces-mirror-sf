# -*- coding: utf-8 -*-
"""
认证授权相关的 Pydantic 模型
"""
from datetime import datetime
from typing import Optional, List, Set

from pydantic import BaseModel, Field


class Permission(BaseModel):
    id: Optional[int] = None
    code: str
    name: str
    description: Optional[str] = ""
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class Role(BaseModel):
    id: Optional[int] = None
    code: str
    name: str
    description: Optional[str] = ""
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class RoleWithPermissions(Role):
    permissions: List[Permission] = []


class UserBase(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    is_active: bool = True
    is_superuser: bool = False


class User(UserBase):
    id: Optional[int] = None
    password_hash: Optional[str] = Field(default=None, exclude=True)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class UserCreate(UserBase):
    password: str = Field(..., min_length=6)
    role_ids: List[int] = []


class UserUpdate(BaseModel):
    username: Optional[str] = None
    password: Optional[str] = None
    is_active: Optional[bool] = None
    is_superuser: Optional[bool] = None
    role_ids: Optional[List[int]] = None


class UserWithAuth(User):
    roles: List[str] = []
    permissions: List[str] = []

    def has_permission(self, code: str) -> bool:
        return self.is_superuser or code in self.permissions

    def has_role(self, code: str) -> bool:
        return code in self.roles


class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class TokenPayload(BaseModel):
    sub: Optional[str] = None
    user_id: Optional[int] = None
    type: Optional[str] = None
    jti: Optional[str] = None


class RefreshToken(BaseModel):
    refresh_token: str


class LoginForm(BaseModel):
    username: str
    password: str


class OperationLog(BaseModel):
    id: Optional[int] = None
    user_id: Optional[int] = None
    username: Optional[str] = ""
    action: Optional[str] = ""
    method: str
    path: str
    query_params: Optional[str] = ""
    client_ip: Optional[str] = ""
    status_code: Optional[int] = None
    duration_ms: Optional[int] = None
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True
