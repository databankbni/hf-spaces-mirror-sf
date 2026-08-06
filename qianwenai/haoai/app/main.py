# -*- coding: utf-8 -*-
"""
应用程序工厂 - 负责创建和配置FastAPI应用程序
"""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import RedirectResponse
from pathlib import Path

# 导入配置和模块
from config import HOST, PORT, JWT_SECRET_KEY, CONFIG_ACCESS_TOKEN
from db.database import get_database  # 数据库单例
from api import proxy_router, subscription_router, config_router, proxy_list_router, auth_router  # API路由
from web import pages_router  # 网页路由
from core.scheduler import ProxyScheduler  # 代理调度器
from core.middleware.operation_log import OperationLogMiddleware  # 操作日志中间件


# 全局调度器实例
scheduler = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    应用程序生命周期管理器
    负责启动和停止时的资源管理
    """
    global scheduler

    # 初始化数据库连接（全局共享单例）
    db = get_database()
    await db.init_db()

    # 初始化 RBAC 默认数据（权限、admin 角色、管理员账号）
    await db.seed_auth_data()

    # 安全提示
    if JWT_SECRET_KEY == "proxy-pool-dev-secret-key-change-me":
        print("警告：正在使用默认 JWT_SECRET_KEY，生产环境请务必通过环境变量修改！")
    if not CONFIG_ACCESS_TOKEN:
        print("警告：未设置 CONFIG_ACCESS_TOKEN，/config/* 配置导出接口当前公开可访问，建议通过环境变量设置访问令牌！")

    # 启动代理调度器（用于定期验证和更新代理池）
    scheduler = ProxyScheduler(db)
    scheduler.start()

    print(f"代理池管理器已启动，访问地址: http://{HOST}:{PORT}")

    yield  # 应用程序运行期间

    # 清理资源
    if scheduler:
        scheduler.stop()
    await db.close()  # 关闭常驻数据库连接
    print("代理池管理器已停止")


# 配置Jinja2模板引擎
# 用于渲染网页模板
templates = Jinja2Templates(directory=str(Path(__file__).parent.parent / "templates"))


class NormalizePathMiddleware(BaseHTTPMiddleware):
    """
    路径规范化中间件
    自动重定向到规范的URL路径格式
    """
    async def dispatch(self, request: Request, call_next):
        # 获取请求路径
        path = request.scope.get("path", "")

        # 对非API和非配置路径进行规范化处理
        if path and not path.startswith("/api") and not path.startswith("/config"):
            # 移除多余的斜杠，确保路径格式规范
            normalized_path = "/" + "/".join(filter(None, path.split("/")))
            if normalized_path != path:
                return RedirectResponse(url=normalized_path)

        # 继续处理请求
        response = await call_next(request)
        return response


def create_app() -> FastAPI:
    """
    创建FastAPI应用程序实例
    配置中间件、路由和静态文件
    """
    app = FastAPI(
        title="代理池管理器",
        description="带有自动验证功能的代理池管理系统",
        version="2.0.0",
        lifespan=lifespan
    )

    # 添加路径规范化中间件
    app.add_middleware(NormalizePathMiddleware)

    # 添加操作日志中间件（需在认证依赖执行后才能获取到 request.state.user）
    app.add_middleware(OperationLogMiddleware)

    # 添加CORS中间件（允许跨域请求）
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # 允许所有来源
        allow_credentials=True,
        allow_methods=["*"],   # 允许所有HTTP方法
        allow_headers=["*"]    # 允许所有请求头
    )

    # 注册API路由
    app.include_router(auth_router)           # 认证授权API
    app.include_router(proxy_router)          # 代理相关API
    app.include_router(subscription_router)   # 订阅相关API
    app.include_router(proxy_list_router)     # 代理列表相关API
    app.include_router(config_router)         # 配置相关API
    app.include_router(pages_router)          # 网页路由

    # 挂载静态文件目录
    if Path("static").exists():
        app.mount("/static", StaticFiles(directory="static"), name="static")

    return app


# 创建应用程序实例
app = create_app()


def run():
    """
    启动应用程序
    使用uvicorn作为ASGI服务器
    """
    import uvicorn
    uvicorn.run(app, host=HOST, port=PORT)


if __name__ == "__main__":
    run()
