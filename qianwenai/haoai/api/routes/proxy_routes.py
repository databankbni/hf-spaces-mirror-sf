# -*- coding: utf-8 -*-
"""
代理API路由
提供代理相关的REST API接口
"""
from typing import Optional
from fastapi import APIRouter, Query, HTTPException, Depends

from core.auth.schemas import UserWithAuth
from core.auth.dependencies import RequirePermission
from schemas.proxy import (
    ProxyResponse,
    ProxyListResponse,
    ProxyRandomResponse,
    ProxyStatsResponse,
    MessageResponse,
    RefreshResponse
)
from services.proxy_service import ProxyService
from db.database import get_database

# 创建API路由器，前缀为/api，标签为Proxy
router = APIRouter(prefix="/api", tags=["Proxy"])


def get_proxy_service() -> ProxyService:
    """
    获取代理服务的工厂函数
    基于全局共享的 Database 单例创建ProxyService实例
    """
    db = get_database()
    return ProxyService(db.proxy_repository)


@router.get("/proxy/random", response_model=ProxyRandomResponse)
async def get_random_proxy(
    limit: int = Query(10, ge=1, le=50, description="返回的代理数量"),
    current_user: UserWithAuth = Depends(RequirePermission("proxy:read"))
):
    """
    获取随机活跃代理
    从活跃代理池中随机抽取指定数量的代理返回
    """
    service = get_proxy_service()
    proxies = await service.get_random_proxy(limit=limit)
    if not proxies:
        raise HTTPException(status_code=404, detail="没有可用的代理")
    return {"total": len(proxies), "items": proxies}


@router.get("/proxy/list", response_model=ProxyListResponse)
async def list_proxies(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=100, description="每页项目数"),
    is_active: Optional[bool] = Query(None, description="按活跃状态过滤"),
    name: Optional[str] = Query(None, description="按名称过滤"),
    country: Optional[str] = Query(None, description="按国家过滤"),
    source: Optional[str] = Query(None, description="按来源过滤"),
    protocol: Optional[str] = Query(None, description="按协议过滤"),
    sort_by: Optional[str] = Query(None, description="排序字段"),
    sort_order: Optional[str] = Query("desc", description="排序方向 asc/desc"),
    speed_min: Optional[float] = Query(None, ge=0, description="最小速度"),
    speed_max: Optional[float] = Query(None, ge=0, description="最大速度"),
    current_user: UserWithAuth = Depends(RequirePermission("proxy:read"))
):
    """
    获取代理列表
    支持分页和多种过滤条件
    """
    service = get_proxy_service()
    skip = (page - 1) * page_size  # 计算跳过的记录数
    items, total = await service.get_proxy_list(
        skip=skip,
        limit=page_size,
        is_active=is_active,
        name=name,
        country=country,
        source=source,
        protocol=protocol,
        sort_by=sort_by,
        sort_order=sort_order,
        speed_min=speed_min,
        speed_max=speed_max
    )
    return ProxyListResponse(
        total=total,  # 总数量
        page=page,  # 当前页码
        page_size=page_size,  # 每页大小
        items=items  # 代理列表
    )


@router.get("/stats", response_model=ProxyStatsResponse)
async def get_stats(
    current_user: UserWithAuth = Depends(RequirePermission("proxy:read"))
):
    """
    获取代理统计信息
    返回代理池的统计概览
    """
    service = get_proxy_service()
    stats = await service.get_stats()
    return ProxyStatsResponse(**stats)


@router.post("/proxy/refresh")
async def refresh_proxies(
    current_user: UserWithAuth = Depends(RequirePermission("proxy:write"))
):
    """
    启动全量代理验证（后台任务）
    立即返回任务状态，前端通过 /proxy/refresh/status 轮询进度
    """
    try:
        service = get_proxy_service()
        state = await service.start_validation()
        return {
            "status": "started" if state["running"] else "already_running",
            "message": state["message"],
            "total": state["total"],
            "completed": state["completed"],
            "active": state["active"],
            "inactive": state["inactive"]
        }
    except Exception as e:
        return {
            "status": "error",
            "message": f"启动验证失败: {str(e)}",
            "total": 0,
            "completed": 0,
            "active": 0,
            "inactive": 0
        }


@router.get("/proxy/refresh/status")
async def get_refresh_status(
    current_user: UserWithAuth = Depends(RequirePermission("proxy:read"))
):
    """
    获取全量验证任务状态
    前端轮询此接口以更新进度
    """
    from services.proxy_service import ProxyService
    state = ProxyService.get_validation_state()
    return {
        "status": "running" if state["running"] else "completed",
        "message": state["message"],
        "total": state["total"],
        "completed": state["completed"],
        "active": state["active"],
        "inactive": state["inactive"],
        "started_at": state["started_at"],
        "finished_at": state["finished_at"]
    }


@router.delete("/proxy/all")
async def delete_all_proxies(
    current_user: UserWithAuth = Depends(RequirePermission("proxy:write"))
):
    """
    删除所有代理
    清空整个代理池
    """
    service = get_proxy_service()
    count = await service.delete_all_proxies()
    return MessageResponse(status="success", message=f"已删除 {count} 个代理")


@router.delete("/proxy/inactive")
async def delete_inactive_proxies(
    current_user: UserWithAuth = Depends(RequirePermission("proxy:write"))
):
    """
    删除所有不活跃代理
    清空代理池中状态为 Inactive 的记录
    """
    service = get_proxy_service()
    count = await service.delete_inactive_proxies()
    return MessageResponse(status="success", message=f"已删除 {count} 个不活跃代理")


@router.delete("/proxy/{protocol}/{ip}/{port}")
async def delete_proxy(
    protocol: str,
    ip: str,
    port: int,
    current_user: UserWithAuth = Depends(RequirePermission("proxy:write"))
):
    """
    删除指定代理
    根据协议、IP和端口删除特定代理
    """
    service = get_proxy_service()
    success = await service.delete_proxy(ip, port, protocol)
    if success:
        return MessageResponse(status="success", message="代理已删除")
    raise HTTPException(status_code=400, detail="删除代理失败")


@router.post("/proxies/import-from-list", response_model=RefreshResponse)
async def import_from_proxy_list(
    url: str = Query(..., description="代理列表文件URL"),
    protocol: str = Query("http", description="默认协议类型 (http/https/socks5)"),
    dedup_enabled: bool = Query(True, description="是否启用去重"),
    current_user: UserWithAuth = Depends(RequirePermission("proxy:write"))
):
    """
    从代理列表文本文件导入代理
    支持格式:
    - protocol://ip:port (如 http://1.2.3.4:8080)
    - ip:port (使用默认协议)
    自动处理 GitHub blob URL 为 raw URL
    """
    try:
        service = get_proxy_service()
        result = await service.import_from_proxy_list(
            url=url,
            default_protocol=protocol,
            enable_dedup=dedup_enabled
        )
        return RefreshResponse(
            status="success",
            message=result["message"],
            success_count=result["success"],
            fail_count=result["fail"]
        )
    except Exception as e:
        return RefreshResponse(
            status="error",
            message=f"导入失败: {str(e)}",
            success_count=0,
            fail_count=0
        )
