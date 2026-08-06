# -*- coding: utf-8 -*-
"""
代理池配置文件
包含应用程序的所有配置参数
"""
import os

# 服务器配置
HOST = "0.0.0.0"  # 监听地址（0.0.0.0表示监听所有网络接口）
PORT = 8080  # 服务端口

# 数据库配置
DATABASE_PATH = "proxy_pool.db"  # SQLite数据库文件路径
GEODB_PATH = "GeoLite2-Country.mmdb"  # GeoIP数据库路径（用于地理位置查询）

# GeoIP 归属地解析配置（代理 Country 属性）
# 两级解析：本地 GeoLite2 mmdb（存在时优先，免费无限速）→ ip-api.com 批量接口（兜底）
GEOIP_BATCH_API_URL = "http://ip-api.com/batch"  # 批量解析接口（免费档仅 HTTP，100 IP/请求）
GEOIP_BATCH_SIZE = 100  # 单次批量请求的 IP 数（ip-api 上限 100）
GEOIP_ENRICH_LIMIT = 1500  # 单次回填任务最多解析的不同 IP 数（免费档 15 请求/分钟）
GEOIP_INTERVAL_MINUTES = 15  # 归属地回填任务周期（分钟）
GEOIP_UNKNOWN_MARK = "--"  # 永久不可解析（私有/保留地址）的哨兵值，避免反复查询

# 代理验证配置
VERIFY_TIMEOUT = 10  # 代理验证超时时间（秒）
MAX_FAIL_COUNT = 3  # 代理最大失败次数，超过此值将从池中移除
POOL_SIZE_MIN = 20  # 代理池最小容量，低于此值会触发获取新代理

# 定时任务配置
FETCH_INTERVAL_MINUTES = 30  # 获取新代理的间隔（分钟）
VALIDATE_INTERVAL_MINUTES = 15  # 验证代理的间隔（分钟）

# 代理新鲜度配置（保证 /config/clash 返回动态有效代理）
FRESHNESS_WINDOW_MINUTES = 15  # 接口只返回最近 N 分钟内验证通过的代理
ACTIVE_RECHECK_INTERVAL_MINUTES = 10  # 活跃代理复查任务周期（分钟）
ACTIVE_STALE_MINUTES = 5  # 活跃代理超过 N 分钟未复查即重验（必须小于复查周期）

# 稳定代理（/config/clash3）追踪配置
STABLE_CHECK_INTERVAL_SECONDS = 30  # 稳定性检查锚定周期（秒）：每轮从开始时刻锚定，保证有效间隔稳定
STABLE_ROUND_BUDGET_SECONDS = 25  # 单轮时间预算（秒）：预算耗尽未完成的代理本轮不记录（不算成功也不算失败）
STABLE_PROXY_TIMEOUT = 15  # 稳定性检查的单代理超时（秒），比主验证（60s）严格，防止慢代理拖垮整轮
STABLE_WINDOW_SECONDS = 180  # 稳定性统计窗口（秒，即连续3分钟）
STABLE_MIN_CHECKS = 5  # 窗口内最少验证次数
STABLE_CANDIDATE_LIMIT = 120  # 每轮稳定性检查的候选代理上限
STABLE_HISTORY_RETENTION_MINUTES = 30  # 历史记录保留时长（同时作为候选排序的通过率回溯窗口）

# 增强验证配置
USE_ENHANCED_VALIDATION = True  # 是否启用增强验证（默认启用）
ENHANCED_VALIDATION_THOROUGHNESS = "standard"  # 验证严格程度：quick(快速), standard(标准), thorough(彻底)
ENHANCED_MAX_CONCURRENT = 50  # 最大并发验证数量
ENHANCED_VALIDATION_TIMEOUT = 15  # 增强验证总超时时间（秒）

# JWT / RBAC 认证配置
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "proxy-pool-dev-secret-key-change-me")
JWT_ALGORITHM = "HS256"
JWT_ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "30"))
JWT_REFRESH_TOKEN_EXPIRE_DAYS = int(os.getenv("JWT_REFRESH_TOKEN_EXPIRE_DAYS", "7"))

# /config/* 配置导出接口访问令牌（为空则不校验，保持向后兼容）
CONFIG_ACCESS_TOKEN = os.getenv("CONFIG_ACCESS_TOKEN", "")

# 默认管理员账号（仅在数据库初始化时使用，生产环境请通过环境变量设置）
DEFAULT_ADMIN_USERNAME = os.getenv("DEFAULT_ADMIN_USERNAME", "admin")
DEFAULT_ADMIN_PASSWORD = os.getenv("DEFAULT_ADMIN_PASSWORD", "adminfan")
