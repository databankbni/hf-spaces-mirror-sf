# -*- coding: utf-8 -*-
"""
Pydantic Schemas for API Request/Response Models
"""
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field


class ProxyBase(BaseModel):
    ip: str = Field(..., description="代理IP地址")
    port: int = Field(..., description="代理端口")
    protocol: str = Field(default="http", description="协议类型 http/https/socks5")


class ProxyCreate(ProxyBase):
    name: str = Field(default="", description="代理名称")
    source: str = Field(default="", description="来源网站")
    username: Optional[str] = Field(default="", description="用户名")
    password: Optional[str] = Field(default="", description="密码")
    uuid: Optional[str] = Field(default="", description="UUID")
    cipher: Optional[str] = Field(default="", description="加密方式")
    network: Optional[str] = Field(default="tcp", description="网络类型")


class ProxyResponse(ProxyBase):
    id: Optional[int] = None
    name: str = ""
    region: Optional[str] = ""
    country: Optional[str] = ""
    city: Optional[str] = ""
    anonymity: Optional[str] = ""
    speed: float = 0.0
    fail_count: int = 0
    success_count: int = 0
    score: int = 100
    source: str = ""
    is_active: bool = True
    last_check_time: Optional[datetime] = None
    last_success_time: Optional[datetime] = None
    created_at: Optional[datetime] = None
    username: str = ""
    password: str = ""
    uuid: str = ""
    cipher: str = ""
    network: str = "tcp"
    verifydata: str = ""

    class Config:
        from_attributes = True


class ProxyListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: List[ProxyResponse]


class ProxyRandomResponse(BaseModel):
    total: int
    items: List[ProxyResponse]


class ProxyStatsResponse(BaseModel):
    total: int
    active: int
    inactive: int
    by_country: dict
    by_source: dict
    by_protocol: dict


class SubscriptionSourceBase(BaseModel):
    url: str = Field(..., description="订阅链接URL")
    name: str = Field(default="", description="订阅名称")
    enabled: bool = Field(default=True, description="是否启用")
    interval: int = Field(default=15, description="更新间隔(分钟)")


class SubscriptionSourceCreate(SubscriptionSourceBase):
    pass


class SubscriptionSourceResponse(SubscriptionSourceBase):
    id: Optional[int] = None
    last_update: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class ValidationConfigBase(BaseModel):
    enabled: bool = Field(default=True, description="是否启用验证")
    interval: int = Field(default=15, description="验证间隔(分钟)")


class ValidationConfigResponse(ValidationConfigBase):
    id: Optional[int] = None
    last_validation: Optional[datetime] = None

    class Config:
        from_attributes = True


class ClashConfigResponse(BaseModel):
    port: int
    socks_port: int = Field(7891, alias="socks-port")
    allow_lan: bool = Field(False, alias="allow-lan")
    mode: str = "Rule"
    log_level: str = Field("info", alias="log-level")
    external_controller: str = Field(":9090", alias="external-controller")
    proxies: List[dict]
    proxy_groups: List[dict] = Field([], alias="proxy-groups")
    rules: List[str]

    class Config:
        populate_by_name = True


class V2RayConfigResponse(BaseModel):
    log: dict
    inbounds: List[dict]
    outbounds: List[dict]
    routing: dict


class HealthResponse(BaseModel):
    status: str
    version: str
    uptime: Optional[float] = None


class MessageResponse(BaseModel):
    status: str
    message: str


class RefreshResponse(BaseModel):
    status: str
    message: str
    success_count: int = 0
    fail_count: int = 0
