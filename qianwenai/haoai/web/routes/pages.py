# -*- coding: utf-8 -*-
"""
Web Pages Routes
"""
from fastapi import APIRouter, Request, Depends, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from jinja2 import Environment, FileSystemLoader
from pathlib import Path

from config import JWT_ACCESS_TOKEN_EXPIRE_MINUTES, CONFIG_ACCESS_TOKEN
from core.auth.schemas import UserWithAuth
from core.auth.service import AuthService
from core.auth.security import create_access_token
from core.auth.dependencies import require_web_user, get_current_user_from_cookie
from db.database import get_database

router = APIRouter()

templates_dir = Path(__file__).parent.parent.parent / "templates"
jinja_env = Environment(loader=FileSystemLoader(str(templates_dir.resolve())), autoescape=True)


def proxy_to_dict(proxy):
    if hasattr(proxy, 'model_dump'):
        d = proxy.model_dump()
    elif hasattr(proxy, 'dict'):
        d = proxy.dict()
    else:
        d = dict(proxy)
    from datetime import datetime
    return {k: v for k, v in d.items() if not isinstance(v, (datetime,))}


def user_to_dict(user: UserWithAuth) -> dict:
    """向模板暴露当前用户信息（隐藏密码哈希）"""
    return {
        "id": user.id,
        "username": user.username,
        "is_active": user.is_active,
        "is_superuser": user.is_superuser,
        "roles": user.roles,
        "permissions": user.permissions,
    }


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, error: str = ""):
    user = await get_current_user_from_cookie(request)
    if user and user.is_active:
        return RedirectResponse(url="/", status_code=302)
    return HTMLResponse(content=jinja_env.get_template("login.html").render(
        request=request,
        error=error
    ))


@router.post("/login")
async def login_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...)
):
    service = AuthService(get_database().auth_repository)
    token = await service.login(username, password)
    if not token:
        return HTMLResponse(content=jinja_env.get_template("login.html").render(
            request=request,
            error="用户名或密码错误"
        ), status_code=401)

    response = RedirectResponse(url="/", status_code=302)
    response.set_cookie(
        key="access_token",
        value=token.access_token,
        httponly=True,
        samesite="lax",
        max_age=int(JWT_ACCESS_TOKEN_EXPIRE_MINUTES) * 60,
        path="/",
    )
    return response


@router.get("/logout")
async def logout():
    response = RedirectResponse(url="/login", status_code=302)
    response.delete_cookie(key="access_token", path="/")
    return response


@router.get("/profile", response_class=HTMLResponse)
async def profile_page(
    request: Request,
    user: UserWithAuth = Depends(require_web_user),
    success: str = "",
    error: str = ""
):
    return HTMLResponse(content=jinja_env.get_template("profile.html").render(
        request=request,
        user=user_to_dict(user),
        active_page="profile",
        success=success,
        error=error
    ))


@router.post("/profile")
async def profile_submit(
    request: Request,
    current_password: str = Form(...),
    new_username: str = Form(""),
    new_password: str = Form(""),
    confirm_password: str = Form(""),
    user: UserWithAuth = Depends(require_web_user)
):
    if new_password and new_password != confirm_password:
        return HTMLResponse(content=jinja_env.get_template("profile.html").render(
            request=request,
            user=user_to_dict(user),
            active_page="profile",
            error="两次输入的新密码不一致"
        ), status_code=400)

    service = AuthService(get_database().auth_repository)
    updated_user, error = await service.update_profile(
        user.id,
        current_password,
        new_username or None,
        new_password or None,
    )

    if error:
        return HTMLResponse(content=jinja_env.get_template("profile.html").render(
            request=request,
            user=user_to_dict(user),
            active_page="profile",
            error=error
        ), status_code=400)

    response = RedirectResponse(url="/profile?success=1", status_code=302)
    # 如果修改了用户名，刷新 Cookie 中的 token，使前端立即显示新用户名
    if updated_user and new_username and new_username != user.username:
        new_token = create_access_token(updated_user.id, updated_user.username)
        response.set_cookie(
            key="access_token",
            value=new_token,
            httponly=True,
            samesite="lax",
            max_age=int(JWT_ACCESS_TOKEN_EXPIRE_MINUTES) * 60,
            path="/",
        )
    return response


@router.get("/", response_class=HTMLResponse)
async def index(request: Request, user: UserWithAuth = Depends(require_web_user)):
    from services.proxy_service import ProxyService

    db = get_database()
    service = ProxyService(db.proxy_repository)
    stats = await service.get_stats()
    proxies, _ = await service.get_proxy_list(skip=0, limit=10, is_active=True)

    return HTMLResponse(content=jinja_env.get_template("index.html").render(
        request=request,
        user=user_to_dict(user),
        active_page="dashboard",
        stats=stats,
        sources=list(stats.get("by_source", {}).keys()),
        recent_proxies=[proxy_to_dict(p) for p in proxies]
    ))


@router.get("/proxies", response_class=HTMLResponse)
async def list_proxies(request: Request, user: UserWithAuth = Depends(require_web_user)):
    from services.proxy_service import ProxyService

    db = get_database()
    service = ProxyService(db.proxy_repository)

    # 获取查询参数
    page = int(request.query_params.get("page", 1))
    is_active = request.query_params.get("is_active")
    name = request.query_params.get("name")
    country = request.query_params.get("country")
    source = request.query_params.get("source")
    protocol = request.query_params.get("protocol")
    sort_by = request.query_params.get("sort_by")
    sort_order = request.query_params.get("sort_order", "desc")
    page_size = min(int(request.query_params.get("page_size", 20)), 100)
    speed_min = request.query_params.get("speed_min")
    speed_max = request.query_params.get("speed_max")

    # 转换is_active为布尔值
    if is_active == "true":
        is_active = True
    elif is_active == "false":
        is_active = False
    else:
        is_active = None

    # 转换speed为浮点数
    if speed_min is not None and speed_min != '':
        speed_min = float(speed_min)
    else:
        speed_min = None
    if speed_max is not None and speed_max != '':
        speed_max = float(speed_max)
    else:
        speed_max = None

    skip = (page - 1) * page_size

    proxies, total = await service.get_proxy_list(
        skip=skip,
        limit=page_size,
        is_active=is_active,
        country=country,
        source=source,
        name=name,
        protocol=protocol,
        sort_by=sort_by,
        sort_order=sort_order,
        speed_min=speed_min,
        speed_max=speed_max
    )

    from urllib.parse import urlencode

    base_params = {}
    if is_active is not None:
        base_params["is_active"] = "true" if is_active else "false"
    if protocol:
        base_params["protocol"] = protocol
    if name:
        base_params["name"] = name
    if country:
        base_params["country"] = country
    if source:
        base_params["source"] = source
    if sort_by:
        base_params["sort_by"] = sort_by
    if sort_order:
        base_params["sort_order"] = sort_order
    if speed_min is not None:
        base_params["speed_min"] = str(speed_min)
    if speed_max is not None:
        base_params["speed_max"] = str(speed_max)
    if page_size != 20:
        base_params["page_size"] = str(page_size)

    base_qs = urlencode(base_params)

    return HTMLResponse(content=jinja_env.get_template("proxies.html").render(
        request=request,
        user=user_to_dict(user),
        active_page="proxies",
        proxies=[proxy_to_dict(p) for p in proxies],
        page=page,
        page_size=page_size,
        total=total,
        is_active=is_active,
        name=name,
        country=country,
        source=source,
        protocol=protocol,
        sort_by=sort_by,
        sort_order=sort_order,
        speed_min=speed_min,
        speed_max=speed_max,
        base_qs=base_qs
    ))


@router.get("/stats", response_class=HTMLResponse)
async def stats_page(request: Request, user: UserWithAuth = Depends(require_web_user)):
    from services.proxy_service import ProxyService

    db = get_database()
    service = ProxyService(db.proxy_repository)
    stats = await service.get_stats()

    return HTMLResponse(content=jinja_env.get_template("stats.html").render(
        request=request,
        user=user_to_dict(user),
        active_page="stats",
        stats=stats,
        sources=list(stats.get("by_source", {}).keys())
    ))


@router.get("/config", response_class=HTMLResponse)
async def config_page(request: Request, user: UserWithAuth = Depends(require_web_user)):
    from services.proxy_service import ProxyService
    from urllib.parse import quote

    db = get_database()
    service = ProxyService(db.proxy_repository)
    proxies = await service.get_verified_proxies(limit=100)
    stats = await service.get_stats()

    # 若设置了 CONFIG_ACCESS_TOKEN，/config/* 接口需要携带 token 参数，
    # 这里把 URL 查询串注入模板，保证页面上的下载/订阅链接和预览请求可用
    token_q = f"?token={quote(CONFIG_ACCESS_TOKEN)}" if CONFIG_ACCESS_TOKEN else ""
    token_qs = f"&token={quote(CONFIG_ACCESS_TOKEN)}" if CONFIG_ACCESS_TOKEN else ""

    return HTMLResponse(content=jinja_env.get_template("config.html").render(
        request=request,
        user=user_to_dict(user),
        active_page="config",
        proxies=[proxy_to_dict(p) for p in proxies],
        stats=stats,
        token_q=token_q,
        token_qs=token_qs
    ))


@router.get("/sources", response_class=HTMLResponse)
async def sources_page(request: Request, user: UserWithAuth = Depends(require_web_user)):
    from services.subscription_service import SubscriptionService

    db = get_database()
    service = SubscriptionService(db.proxy_repository, db.subscription_repository)
    sources = await service.get_all_sources()
    val_config = await service.get_validation_config()

    return HTMLResponse(content=jinja_env.get_template("sources.html").render(
        request=request,
        user=user_to_dict(user),
        active_page="sources",
        sources=sources,
        val_config=val_config
    ))


@router.get("/about", response_class=HTMLResponse)
async def about_page(request: Request, user: UserWithAuth = Depends(require_web_user)):
    return HTMLResponse(content=jinja_env.get_template("about.html").render(
        request=request,
        user=user_to_dict(user),
        active_page="about"
    ))
