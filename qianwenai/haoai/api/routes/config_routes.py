# -*- coding: utf-8 -*-
"""
Config API Routes - Clash/V2Ray Configuration Generation
"""
import hmac
from typing import Optional
from fastapi import APIRouter, Query, HTTPException, Depends
from fastapi.responses import JSONResponse, Response

from schemas.proxy import ClashConfigResponse, V2RayConfigResponse
from services.proxy_service import ProxyService
from core.config_generator import ConfigGenerator
from db.database import get_database
from config import FRESHNESS_WINDOW_MINUTES, CONFIG_ACCESS_TOKEN, STABLE_WINDOW_SECONDS, STABLE_MIN_CHECKS


async def verify_config_token(token: Optional[str] = Query(None)):
    """
    可选的静态访问令牌校验（供 Clash/V2Ray 客户端订阅使用）。
    设置 CONFIG_ACCESS_TOKEN 后要求查询参数 token 与之相等；
    未设置（空字符串）时保持公开访问，向后兼容。
    """
    if not CONFIG_ACCESS_TOKEN:
        return
    if not token or not hmac.compare_digest(token, CONFIG_ACCESS_TOKEN):
        raise HTTPException(status_code=403, detail="无效或缺失的访问令牌")


router = APIRouter(
    prefix="/config",
    tags=["Config"],
    dependencies=[Depends(verify_config_token)],
)


def get_proxy_service() -> ProxyService:
    db = get_database()
    return ProxyService(db.proxy_repository)


@router.get("/clash", response_model=ClashConfigResponse)
async def get_clash_config(
    count: int = Query(100, ge=1, le=100, description="Number of proxies (max 100)"),
    name_prefix: str = Query("proxy", description="Proxy name prefix"),
    max_age: int = Query(FRESHNESS_WINDOW_MINUTES, ge=0, le=1440, description="只返回最近N分钟内验证通过的代理，0=不限制")
):
    service = get_proxy_service()

    async def _query(max_age_minutes: Optional[int]):
        # 只导出 SOCKS5 协议且 active 的代理；按 score 降序取前 count 台
        proxies, _ = await service.get_proxy_list(
            skip=0,
            limit=count,
            is_active=True,
            protocol="socks5",
            sort_by="score",
            sort_order="desc",
            max_age_minutes=max_age_minutes
        )
        return proxies

    # 优先返回新鲜度窗口内的代理；为空时降级为不限制新鲜度，保证可用性不劣于旧行为
    proxies = await _query(max_age if max_age > 0 else None)
    if not proxies and max_age > 0:
        proxies = await _query(None)

    if not proxies:
        raise HTTPException(status_code=404, detail="No available SOCKS5 proxies")

    # 同协议内按 score 从大到小（已全是 socks5，保留保险排序）
    proxies.sort(key=lambda p: -p.score)

    config = ConfigGenerator.generate_clash_config(proxies, name_prefix)
    return JSONResponse(content=config)


@router.get("/clash3", response_model=ClashConfigResponse)
async def get_stable_clash_config(
    count: int = Query(100, ge=1, le=100, description="Number of proxies (max 100)"),
    name_prefix: str = Query("proxy", description="Proxy name prefix")
):
    # 只导出持续稳定的代理：连续3分钟内被验证不少于5次且全部严格通过
    db = get_database()
    proxies = await db.proxy_repository.get_stable_proxies(
        window_seconds=STABLE_WINDOW_SECONDS,
        min_checks=STABLE_MIN_CHECKS,
        limit=count
    )

    if not proxies:
        raise HTTPException(
            status_code=404,
            detail="暂无持续稳定的代理（需连续3分钟内被验证不少于5次且全部严格通过，请等待稳定性检查积累数据）"
        )

    config = ConfigGenerator.generate_clash_config(proxies, name_prefix)
    return JSONResponse(content=config)


@router.get("/v2ray", response_model=V2RayConfigResponse)
async def get_v2ray_config(
    count: int = Query(100, ge=1, le=100, description="Number of proxies (max 100)"),
    name_prefix: str = Query("proxy", description="Proxy name prefix")
):
    service = get_proxy_service()
    proxies, _ = await service.get_proxy_list(
        skip=0,
        limit=count,
        is_active=True,
        sort_by="score",
        sort_order="desc"
    )

    if not proxies:
        raise HTTPException(status_code=404, detail="No available proxies")

    config = ConfigGenerator.generate_v2ray_config(proxies, name_prefix)
    return JSONResponse(content=config)


@router.get("/clash/subscribe")
async def subscribe_clash_config(
    count: int = Query(0, ge=0, le=500, description="Number of proxies (0 = all active)"),
    protocol: Optional[str] = Query(None, description="Filter by protocol (http/https/socks5/...)"),
    sort_by: str = Query("score", description="Sort field"),
    sort_order: str = Query("desc", description="Sort order asc/desc")
):
    service = get_proxy_service()

    if count > 0:
        proxies, _ = await service.get_proxy_list(
            skip=0,
            limit=count,
            is_active=True,
            protocol=protocol,
            sort_by=sort_by,
            sort_order=sort_order
        )
    else:
        proxies, _ = await service.get_proxy_list(
            skip=0,
            limit=500,
            is_active=True,
            protocol=protocol,
            sort_by=sort_by,
            sort_order=sort_order
        )

    if not proxies:
        raise HTTPException(status_code=404, detail="No available proxies")

    yaml_content = ConfigGenerator.generate_clash_yaml(proxies, "proxy")
    return Response(
        content=yaml_content,
        media_type="application/x-yaml",
        headers={"Content-Disposition": "attachment; filename=clash.yaml"}
    )


@router.get("/v2ray/subscribe")
async def subscribe_v2ray_config(
    count: int = Query(0, ge=0, le=500, description="Number of proxies (0 = all active)"),
    protocol: Optional[str] = Query(None, description="Filter by protocol"),
    sort_by: str = Query("score", description="Sort field"),
    sort_order: str = Query("desc", description="Sort order asc/desc")
):
    service = get_proxy_service()

    if count > 0:
        proxies, _ = await service.get_proxy_list(
            skip=0,
            limit=count,
            is_active=True,
            protocol=protocol,
            sort_by=sort_by,
            sort_order=sort_order
        )
    else:
        proxies, _ = await service.get_proxy_list(
            skip=0,
            limit=500,
            is_active=True,
            protocol=protocol,
            sort_by=sort_by,
            sort_order=sort_order
        )

    if not proxies:
        raise HTTPException(status_code=404, detail="No available proxies")

    config = ConfigGenerator.generate_v2ray_config(proxies, "proxy")
    return JSONResponse(content=config)


@router.get("/clash/download")
async def download_clash_config(
    protocol: Optional[str] = Query(None, description="Filter by protocol"),
    sort_by: str = Query("score", description="Sort field"),
    sort_order: str = Query("desc", description="Sort order asc/desc")
):
    service = get_proxy_service()
    proxies, _ = await service.get_proxy_list(
        skip=0,
        limit=100,
        is_active=True,
        protocol=protocol,
        sort_by=sort_by,
        sort_order=sort_order
    )

    if not proxies:
        raise HTTPException(status_code=404, detail="No available proxies")

    yaml_content = ConfigGenerator.generate_clash_yaml(proxies, "proxy")
    return Response(
        content=yaml_content,
        media_type="application/x-yaml",
        headers={"Content-Disposition": "attachment; filename=clash.yaml"}
    )
