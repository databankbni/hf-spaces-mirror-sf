# -*- coding: utf-8 -*-
"""
代理数据模型定义
定义代理、订阅源、验证配置等核心数据结构
"""
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field


class Proxy(BaseModel):
    """
    代理服务器数据模型
    表示单个代理服务器的完整信息
    """
    id: Optional[int] = None  # 数据库ID
    ip: str = Field(..., description="代理IP地址")  # 代理服务器IP地址
    port: int = Field(..., description="代理端口")  # 代理服务器端口
    protocol: str = Field(default="http", description="协议类型 http/https/socks5")  # 代理协议类型
    name: str = Field(default="", description="代理名称")  # 代理名称（可选）
    region: Optional[str] = Field(default="", description="归属地")  # 地区/省份
    country: Optional[str] = Field(default="", description="国家")  # 国家代码
    city: Optional[str] = Field(default="", description="城市")  # 城市名称
    anonymity: Optional[str] = Field(default="", description="匿名度")  # 匿名级别：透明/匿名/高匿
    speed: Optional[float] = Field(default=0.0, description="响应速度(秒)")  # 响应时间
    fail_count: int = Field(default=0, description="失败次数")  # 验证失败次数
    success_count: int = Field(default=0, description="成功次数")  # 验证成功次数
    score: int = Field(default=100, description="可用性评分")  # 综合评分（0-100）
    source: str = Field(default="", description="来源网站")  # 代理来源
    is_active: bool = Field(default=False, description="是否激活")  # 是否可用
    last_check_time: Optional[datetime] = None  # 最后检查时间
    last_success_time: Optional[datetime] = None  # 最后成功时间
    created_at: Optional[datetime] = None  # 创建时间
    updated_at: Optional[datetime] = None  # 更新时间

    # 额外的认证信息（用于需要认证的代理）
    username: Optional[str] = Field(default="", description="用户名")  # 代理用户名
    password: Optional[str] = Field(default="", description="密码")  # 代理密码
    uuid: Optional[str] = Field(default="", description="UUID")  # VMess等协议的UUID
    cipher: Optional[str] = Field(default="", description="加密方式")  # 加密算法
    network: Optional[str] = Field(default="tcp", description="网络类型")  # 网络协议
    sni: Optional[str] = Field(default="", description="SNI域名")  # Server Name Indication
    dedup_key: Optional[str] = Field(default="", description="去重标识")  # 用于支持禁用去重
    verifydata: Optional[str] = Field(default="", description="验证响应数据")  # 验证成功时保存的响应数据

    class Config:
        from_attributes = True  # 支持从ORM模型转换

    @property
    def proxy_url(self) -> str:
        """获取代理的基础URL（IP:端口格式）"""
        return f"{self.ip}:{self.port}"

    @property
    def full_url(self) -> str:
        """获取代理的完整URL（协议://IP:端口格式）"""
        return f"{self.protocol}://{self.ip}:{self.port}"


class ProxyResponse(BaseModel):
    """
    代理列表响应模型
    用于API返回分页的代理列表
    """
    total: int  # 总数量
    page: int  # 当前页码
    page_size: int  # 每页大小
    items: List[Proxy]  # 代理列表


class ProxyStats(BaseModel):
    """
    代理统计信息模型
    提供代理池的统计概览
    """
    total: int  # 总代理数量
    active: int  # 活跃代理数量
    inactive: int  # 非活跃代理数量
    by_country: dict  # 按国家分组统计
    by_source: dict  # 按来源分组统计
    by_protocol: dict  # 按协议分组统计


class ClashConfig(BaseModel):
    """
    Clash代理配置文件模型
    用于生成Clash兼容的配置
    """
    proxies: List[dict]  # 代理配置列表
    proxy_groups: List[dict]  # 代理组配置


class SubscriptionSource(BaseModel):
    """
    订阅源数据模型
    表示代理订阅链接的来源
    """
    id: Optional[int] = None  # 数据库ID
    url: str = Field(..., description="订阅链接URL")  # 订阅链接地址
    name: str = Field(default="", description="订阅名称")  # 订阅源名称
    enabled: bool = Field(default=True, description="是否启用")  # 是否启用此订阅源
    dedup_enabled: bool = Field(default=True, description="是否启用去重")  # 是否启用去重
    interval: int = Field(default=15, description="更新间隔(分钟)")  # 自动更新间隔
    last_update: Optional[datetime] = None  # 最后更新时间
    created_at: Optional[datetime] = None  # 创建时间
    updated_at: Optional[datetime] = None  # 更新时间

    class Config:
        from_attributes = True


class ProxyListSource(BaseModel):
    """
    代理列表源数据模型
    表示从纯文本代理列表导入的配置
    """
    id: Optional[int] = None  # 数据库ID
    url: str = Field(..., description="代理列表URL")  # 代理列表文件地址
    name: str = Field(default="", description="源名称")  # 源名称
    enabled: bool = Field(default=True, description="是否启用")  # 是否启用自动导入
    dedup_enabled: bool = Field(default=True, description="是否启用去重")  # 是否启用去重
    protocol: str = Field(default="http", description="默认协议类型")  # 默认协议
    interval: int = Field(default=15, description="更新间隔(分钟)")  # 自动更新间隔
    last_update: Optional[datetime] = None  # 最后更新时间
    created_at: Optional[datetime] = None  # 创建时间
    updated_at: Optional[datetime] = None  # 更新时间

    class Config:
        from_attributes = True


class ValidationConfig(BaseModel):
    """
    验证配置数据模型
    控制代理验证的行为
    """
    id: Optional[int] = None  # 数据库ID
    enabled: bool = Field(default=True, description="是否启用验证")  # 是否启用自动验证
    interval: int = Field(default=15, description="验证间隔(分钟)")  # 验证间隔时间
    last_validation: Optional[datetime] = None  # 最后验证时间

    class Config:
        from_attributes = True
