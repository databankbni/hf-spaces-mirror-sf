# -*- coding: utf-8 -*-
"""
数据库连接管理器
负责数据库初始化和仓库实例管理
"""
import asyncio
import threading
from typing import Optional

import aiosqlite

from config import DATABASE_PATH, DEFAULT_ADMIN_USERNAME, DEFAULT_ADMIN_PASSWORD
from core.auth.security import get_password_hash
from core.auth.service import AuthService
from .repositories.proxy_repository import ProxyRepository
from .repositories.subscription_repository import SubscriptionRepository
from .repositories.proxy_list_repository import ProxyListRepository
from .repositories.auth_repository import AuthRepository


class Database:
    """
    数据库管理器类
    管理SQLite数据库连接和表结构初始化
    """
    def __init__(self, db_path: str = "proxy_pool.db"):
        self.db_path = db_path  # 数据库文件路径
        self._lock = asyncio.Lock()  # 写事务串行化锁（属于实例，随单例跨请求共享）
        self._conn: Optional[aiosqlite.Connection] = None  # 常驻共享连接（懒加载打开）
        self._connect_lock = asyncio.Lock()  # 保护连接懒加载，避免并发重复建立
        self._proxy_repo: Optional[ProxyRepository] = None  # 代理仓库实例
        self._subscription_repo: Optional[SubscriptionRepository] = None  # 订阅仓库实例
        self._proxy_list_repo: Optional[ProxyListRepository] = None  # 代理列表仓库实例
        self._auth_repo: Optional[AuthRepository] = None  # 认证授权仓库实例

    @property
    def write_lock(self) -> asyncio.Lock:
        """
        写操作串行化锁
        共享连接上所有写操作（含多语句事务）必须持有此锁，
        防止单语句写入被并入他人未提交的事务
        """
        return self._lock

    async def connect(self) -> aiosqlite.Connection:
        """
        获取常驻共享连接（懒加载打开）
        开启 WAL 与 busy_timeout；isolation_level=None 表示自动提交，
        多语句写事务由仓库层用显式 BEGIN IMMEDIATE ... COMMIT 控制
        """
        if self._conn is None:
            async with self._connect_lock:
                if self._conn is None:
                    conn = await aiosqlite.connect(self.db_path, isolation_level=None)
                    conn.row_factory = aiosqlite.Row
                    await conn.execute("PRAGMA journal_mode=WAL")
                    await conn.execute("PRAGMA busy_timeout=30000")
                    self._conn = conn
        return self._conn

    async def close(self) -> None:
        """关闭常驻连接（应用退出时调用）"""
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    async def init_db(self):
        """
        初始化数据库表结构
        创建代理表、订阅源表和验证配置表
        """
        db = await self.connect()
        # 创建代理表
        await db.execute("""
            CREATE TABLE IF NOT EXISTS proxies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 主键ID
                ip TEXT NOT NULL,  -- IP地址
                sni TEXT DEFAULT '',  -- SNI域名
                port INTEGER NOT NULL,  -- 端口号
                protocol TEXT DEFAULT 'http',  -- 协议类型
                name TEXT DEFAULT '',  -- 代理名称
                region TEXT DEFAULT '',  -- 地区
                country TEXT DEFAULT '',  -- 国家
                city TEXT DEFAULT '',  -- 城市
                anonymity TEXT DEFAULT '',  -- 匿名度
                speed REAL DEFAULT 0.0,  -- 响应速度
                fail_count INTEGER DEFAULT 0,  -- 失败次数
                success_count INTEGER DEFAULT 0,  -- 成功次数
                score INTEGER DEFAULT 100,  -- 评分
                source TEXT DEFAULT '',  -- 来源
                is_active INTEGER DEFAULT 1,  -- 是否活跃
                last_check_time TEXT,  -- 最后检查时间
                last_success_time TEXT,  -- 最后成功时间
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,  -- 创建时间
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,  -- 更新时间
                username TEXT DEFAULT '',  -- 用户名
                password TEXT DEFAULT '',  -- 密码
                uuid TEXT DEFAULT '',  -- UUID
                cipher TEXT DEFAULT '',  -- 加密方式
                network TEXT DEFAULT 'tcp',  -- 网络类型
                dedup_key TEXT DEFAULT '',  -- 去重标识（用于支持禁用去重时的重复插入）
                verifydata TEXT DEFAULT '',  -- 验证成功时保存的响应数据（JSON格式）
                UNIQUE(dedup_key)  -- 使用dedup_key作为唯一约束
            )
        """)

        # 为已有表添加 verifydata 列（兼容升级）：先查列是否存在，避免裸 except
        async with db.execute("PRAGMA table_info(proxies)") as cursor:
            proxy_columns = [row[1] for row in await cursor.fetchall()]
        if "verifydata" not in proxy_columns:
            await db.execute("ALTER TABLE proxies ADD COLUMN verifydata TEXT DEFAULT ''")

        # 创建索引以提高查询性能
        await db.execute("""
            CREATE INDEX IF NOT EXISTS idx_proxy_ip_port ON proxies(ip, port)
        """)  # IP和端口的联合索引
        await db.execute("""
            CREATE INDEX IF NOT EXISTS idx_proxy_score ON proxies(score DESC)
        """)  # 评分降序索引
        await db.execute("""
            CREATE INDEX IF NOT EXISTS idx_proxy_is_active ON proxies(is_active)
        """)  # 活跃状态索引
        await db.execute("""
            CREATE INDEX IF NOT EXISTS idx_proxy_active_check_time ON proxies(is_active, last_check_time)
        """)  # 活跃状态+检查时间的复合索引（热查询过滤排序用）
        await db.execute("""
            CREATE INDEX IF NOT EXISTS idx_proxy_active_score ON proxies(is_active, score)
        """)  # 活跃状态+评分的复合索引（活跃代理按评分取妙用）

        # 创建稳定代理验证历史表（供 /config/clash3 统计持续稳定的代理）
        await db.execute("""
            CREATE TABLE IF NOT EXISTS proxy_stability_checks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 主键ID
                proxy_id INTEGER NOT NULL,  -- 代理ID
                check_time TEXT NOT NULL,  -- 检查时间（ISO时间戳，与全库现有写法一致）
                success INTEGER NOT NULL  -- 是否严格校验通过（1=通过 0=失败）
            )
        """)
        await db.execute("""
            CREATE INDEX IF NOT EXISTS idx_stability_proxy_time ON proxy_stability_checks(proxy_id, check_time)
        """)  # 按代理+时间窗口统计的复合索引
        await db.execute("""
            CREATE INDEX IF NOT EXISTS idx_stability_time ON proxy_stability_checks(check_time)
        """)  # 按时间清理超龄记录的索引

        # 创建订阅源表
        await db.execute("""
            CREATE TABLE IF NOT EXISTS subscription_sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 主键ID
                url TEXT NOT NULL UNIQUE,  -- 订阅链接URL
                name TEXT DEFAULT '',  -- 订阅源名称
                enabled INTEGER DEFAULT 1,  -- 是否启用
                dedup_enabled INTEGER DEFAULT 1,  -- 是否启用去重
                interval INTEGER DEFAULT 15,  -- 更新间隔（分钟）
                last_update TEXT,  -- 最后更新时间
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,  -- 创建时间
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP  -- 更新时间
            )
        """)

        # 创建代理列表源表
        await db.execute("""
            CREATE TABLE IF NOT EXISTS proxy_list_sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 主键ID
                url TEXT NOT NULL UNIQUE,  -- 代理列表URL
                name TEXT DEFAULT '',  -- 源名称
                enabled INTEGER DEFAULT 1,  -- 是否启用
                dedup_enabled INTEGER DEFAULT 1,  -- 是否启用去重
                protocol TEXT DEFAULT 'http',  -- 默认协议类型
                interval INTEGER DEFAULT 15,  -- 更新间隔（分钟）
                last_update TEXT,  -- 最后更新时间
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,  -- 创建时间
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP  -- 更新时间
            )
        """)

        # 插入默认代理列表源（GitHub blob URL 会在解析时自动转换为 raw URL）
        await db.execute("""
            INSERT OR IGNORE INTO proxy_list_sources (url, name, enabled, dedup_enabled, protocol, interval)
            VALUES ('https://github.com/iplocate/free-proxy-list/blob/main/all-proxies.txt',
                    'MyProxy', 1, 1, 'socks5', 15)
        """)

        # 创建验证配置表
        await db.execute("""
            CREATE TABLE IF NOT EXISTS validation_config (
                id INTEGER PRIMARY KEY CHECK (id = 1),  -- 固定ID为1
                enabled INTEGER DEFAULT 1,  -- 是否启用验证
                interval INTEGER DEFAULT 15,  -- 验证间隔（分钟）
                last_validation TEXT  -- 最后验证时间
            )
        """)

        # 插入默认验证配置
        await db.execute("""
            INSERT OR IGNORE INTO validation_config (id, enabled, interval) VALUES (1, 1, 15)
        """)

        # 创建 RBAC 用户表
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                is_active INTEGER DEFAULT 1,
                is_superuser INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 创建角色表
        await db.execute("""
            CREATE TABLE IF NOT EXISTS roles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                description TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 创建权限表
        await db.execute("""
            CREATE TABLE IF NOT EXISTS permissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                description TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 用户-角色关联表
        await db.execute("""
            CREATE TABLE IF NOT EXISTS user_roles (
                user_id INTEGER NOT NULL,
                role_id INTEGER NOT NULL,
                PRIMARY KEY (user_id, role_id),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (role_id) REFERENCES roles(id) ON DELETE CASCADE
            )
        """)

        # 角色-权限关联表
        await db.execute("""
            CREATE TABLE IF NOT EXISTS role_permissions (
                role_id INTEGER NOT NULL,
                permission_id INTEGER NOT NULL,
                PRIMARY KEY (role_id, permission_id),
                FOREIGN KEY (role_id) REFERENCES roles(id) ON DELETE CASCADE,
                FOREIGN KEY (permission_id) REFERENCES permissions(id) ON DELETE CASCADE
            )
        """)

        # 操作日志表
        await db.execute("""
            CREATE TABLE IF NOT EXISTS operation_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                username TEXT DEFAULT '',
                action TEXT DEFAULT '',
                method TEXT NOT NULL,
                path TEXT NOT NULL,
                query_params TEXT DEFAULT '',
                client_ip TEXT DEFAULT '',
                status_code INTEGER,
                duration_ms INTEGER,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        # 连接处于自动提交模式（isolation_level=None），每条语句即建即生效，无需 commit

    @property
    def proxy_repository(self) -> ProxyRepository:
        """
        获取代理仓库实例（懒加载）
        """
        if self._proxy_repo is None:
            self._proxy_repo = ProxyRepository(self)
        return self._proxy_repo

    @property
    def subscription_repository(self) -> SubscriptionRepository:
        """
        获取订阅仓库实例（懒加载）
        """
        if self._subscription_repo is None:
            self._subscription_repo = SubscriptionRepository(self)
        return self._subscription_repo

    @property
    def proxy_list_repository(self) -> ProxyListRepository:
        """
        获取代理列表仓库实例（懒加载）
        """
        if self._proxy_list_repo is None:
            self._proxy_list_repo = ProxyListRepository(self)
        return self._proxy_list_repo

    @property
    def auth_repository(self) -> AuthRepository:
        """
        获取认证授权仓库实例（懒加载）
        """
        if self._auth_repo is None:
            self._auth_repo = AuthRepository(self)
        return self._auth_repo

    async def seed_auth_data(self) -> None:
        """
        初始化默认权限、admin 角色和管理员用户（幂等）
        """
        repo = self.auth_repository
        service = AuthService(repo)

        # 确保内置权限存在
        await service.ensure_permissions()

        # 确保 admin 角色存在并绑定全部权限
        admin_role = await repo.get_role_by_code("admin")
        if not admin_role:
            role_id = await repo.create_role("admin", "管理员", "拥有所有权限")
        else:
            role_id = admin_role.id

        # 为 admin 角色绑定全部权限（单事务批量绑定）
        permissions = await repo.list_permissions()
        await repo.assign_permissions_to_role(
            role_id, [perm.id for perm in permissions if perm.id is not None]
        )

        # 确保默认管理员用户存在
        existing = await repo.get_user_by_username(DEFAULT_ADMIN_USERNAME)
        if not existing:
            user_id = await repo.create_user(
                username=DEFAULT_ADMIN_USERNAME,
                password_hash=get_password_hash(DEFAULT_ADMIN_PASSWORD),
                is_active=True,
                is_superuser=True,
            )
            await repo.assign_role_to_user(user_id, role_id)


_default_database: Optional[Database] = None
_default_database_lock = threading.Lock()


def get_database() -> Database:
    """
    获取全局共享的 Database 单例（懒创建，线程/协程安全）
    所有路由、页面、依赖工厂与调度器统一使用此单例，
    保证连接复用且写锁跨请求生效
    """
    global _default_database
    if _default_database is None:
        with _default_database_lock:
            if _default_database is None:
                _default_database = Database(DATABASE_PATH)
    return _default_database
