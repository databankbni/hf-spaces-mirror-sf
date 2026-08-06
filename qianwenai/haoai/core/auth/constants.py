# -*- coding: utf-8 -*-
"""
权限常量定义
参考 fastapi-admin-v2 的 RBAC 设计，采用 resource:action 形式的权限码。
"""

# 代理池相关
PERM_PROXY_READ = "proxy:read"
PERM_PROXY_WRITE = "proxy:write"

# 订阅源 / 代理列表源
PERM_SOURCE_READ = "source:read"
PERM_SOURCE_WRITE = "source:write"

# 配置生成 / 验证配置
PERM_CONFIG_READ = "config:read"
PERM_CONFIG_WRITE = "config:write"

# 系统管理
PERM_USER_MANAGE = "user:manage"
PERM_ROLE_MANAGE = "role:manage"
PERM_LOG_READ = "log:read"

# 所有内置权限（用于初始化默认 admin 角色）
ALL_PERMISSIONS = [
    PERM_PROXY_READ,
    PERM_PROXY_WRITE,
    PERM_SOURCE_READ,
    PERM_SOURCE_WRITE,
    PERM_CONFIG_READ,
    PERM_CONFIG_WRITE,
    PERM_USER_MANAGE,
    PERM_ROLE_MANAGE,
    PERM_LOG_READ,
]

# 权限码 -> 可读名称
PERMISSION_LABELS = {
    PERM_PROXY_READ: "代理查看",
    PERM_PROXY_WRITE: "代理管理",
    PERM_SOURCE_READ: "订阅源/列表源查看",
    PERM_SOURCE_WRITE: "订阅源/列表源管理",
    PERM_CONFIG_READ: "配置查看",
    PERM_CONFIG_WRITE: "配置管理",
    PERM_USER_MANAGE: "用户管理",
    PERM_ROLE_MANAGE: "角色管理",
    PERM_LOG_READ: "操作日志查看",
}
