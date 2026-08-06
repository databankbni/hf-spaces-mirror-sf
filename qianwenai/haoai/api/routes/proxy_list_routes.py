# -*- coding: utf-8 -*-
"""
Proxy List API Routes
"""
from fastapi import APIRouter, Query, HTTPException, Depends

from core.auth.schemas import UserWithAuth
from core.auth.dependencies import RequirePermission
from schemas.proxy import MessageResponse, RefreshResponse
from services.proxy_list_service import ProxyListService
from db.database import get_database

router = APIRouter(prefix="/api", tags=["ProxyList"])


def get_proxy_list_service() -> ProxyListService:
    db = get_database()
    return ProxyListService(db.proxy_repository, db.proxy_list_repository)


@router.get("/proxy-lists", response_model=dict)
async def get_proxy_lists(
    current_user: UserWithAuth = Depends(RequirePermission("source:read"))
):
    service = get_proxy_list_service()
    sources = await service.get_all_sources()
    return {"sources": sources}


@router.post("/proxy-lists", response_model=MessageResponse)
async def add_proxy_list(
    url: str = Query(..., description="代理列表URL"),
    name: str = Query("", description="源名称"),
    enabled: bool = Query(True, description="是否启用"),
    dedup_enabled: bool = Query(True, description="是否启用去重"),
    protocol: str = Query("http", description="默认协议类型"),
    interval: int = Query(15, description="更新间隔(分钟)"),
    current_user: UserWithAuth = Depends(RequirePermission("source:write"))
):
    from core.models import ProxyListSource
    service = get_proxy_list_service()
    source = ProxyListSource(
        url=url, name=name, enabled=enabled,
        dedup_enabled=dedup_enabled, protocol=protocol, interval=interval
    )
    success = await service.add_source(source)
    if success:
        return MessageResponse(status="success", message="代理列表源添加成功")
    raise HTTPException(status_code=400, detail="代理列表源添加失败，可能已存在")


@router.put("/proxy-lists/{source_id}", response_model=MessageResponse)
async def update_proxy_list(
    source_id: int,
    name: str = Query("", description="源名称"),
    enabled: bool = Query(True, description="是否启用"),
    dedup_enabled: bool = Query(True, description="是否启用去重"),
    protocol: str = Query("http", description="默认协议类型"),
    interval: int = Query(15, description="更新间隔(分钟)"),
    current_user: UserWithAuth = Depends(RequirePermission("source:write"))
):
    from core.models import ProxyListSource
    service = get_proxy_list_service()
    source = ProxyListSource(
        id=source_id, url="", name=name, enabled=enabled,
        dedup_enabled=dedup_enabled, protocol=protocol, interval=interval
    )
    success = await service.update_source(source)
    if success:
        return MessageResponse(status="success", message="代理列表源更新成功")
    raise HTTPException(status_code=400, detail="代理列表源更新失败")


@router.delete("/proxy-lists/{source_id}", response_model=MessageResponse)
async def delete_proxy_list(
    source_id: int,
    current_user: UserWithAuth = Depends(RequirePermission("source:write"))
):
    service = get_proxy_list_service()
    await service.delete_source(source_id)
    return MessageResponse(status="success", message="代理列表源删除成功")


@router.post("/proxy-lists/{source_id}/refresh", response_model=RefreshResponse)
async def refresh_proxy_list(
    source_id: int,
    current_user: UserWithAuth = Depends(RequirePermission("source:write"))
):
    try:
        service = get_proxy_list_service()
        success, fail = await service.refresh_source(source_id)
        return RefreshResponse(
            status="success",
            message=f"成功导入 {success} 个代理",
            success_count=success,
            fail_count=fail
        )
    except Exception as e:
        return RefreshResponse(
            status="error",
            message=f"刷新代理列表源失败: {str(e)}",
            success_count=0,
            fail_count=0
        )


@router.get("/proxy-lists/refresh-all", response_model=RefreshResponse)
async def refresh_all_proxy_lists(
    current_user: UserWithAuth = Depends(RequirePermission("source:write"))
):
    try:
        service = get_proxy_list_service()
        success, fail = await service.refresh_all_sources()
        return RefreshResponse(
            status="success",
            message=f"共成功导入 {success} 个代理",
            success_count=success,
            fail_count=fail
        )
    except Exception as e:
        return RefreshResponse(
            status="error",
            message=f"刷新所有代理列表源失败: {str(e)}",
            success_count=0,
            fail_count=0
        )
