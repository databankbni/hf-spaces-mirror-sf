# -*- coding: utf-8 -*-
"""
Subscription API Routes
"""
from fastapi import APIRouter, Query, HTTPException, Depends

from core.auth.schemas import UserWithAuth
from core.auth.dependencies import RequirePermission
from schemas.proxy import (
    SubscriptionSourceCreate,
    SubscriptionSourceResponse,
    ValidationConfigResponse,
    MessageResponse,
    RefreshResponse
)
from services.subscription_service import SubscriptionService
from db.database import get_database

router = APIRouter(prefix="/api", tags=["Subscription"])


def get_subscription_service() -> SubscriptionService:
    db = get_database()
    return SubscriptionService(db.proxy_repository, db.subscription_repository)


@router.get("/sources", response_model=dict)
async def get_sources(
    current_user: UserWithAuth = Depends(RequirePermission("source:read"))
):
    service = get_subscription_service()
    sources = await service.get_all_sources()
    return {"sources": sources}


@router.post("/sources", response_model=MessageResponse)
async def add_source(
    url: str = Query(..., description="订阅链接URL"),
    name: str = Query("", description="订阅名称"),
    enabled: bool = Query(True, description="是否启用"),
    dedup_enabled: bool = Query(True, description="是否启用去重"),
    interval: int = Query(15, description="更新间隔(分钟)"),
    current_user: UserWithAuth = Depends(RequirePermission("source:write"))
):
    from core.models import SubscriptionSource
    service = get_subscription_service()
    source = SubscriptionSource(url=url, name=name, enabled=enabled, dedup_enabled=dedup_enabled, interval=interval)
    success = await service.add_source(source)
    if success:
        return MessageResponse(status="success", message="订阅源添加成功")
    raise HTTPException(status_code=400, detail="订阅源添加失败，可能已存在")


@router.put("/sources/{source_id}", response_model=MessageResponse)
async def update_source(
    source_id: int,
    name: str = Query("", description="订阅名称"),
    enabled: bool = Query(True, description="是否启用"),
    dedup_enabled: bool = Query(True, description="是否启用去重"),
    interval: int = Query(15, description="更新间隔(分钟)"),
    current_user: UserWithAuth = Depends(RequirePermission("source:write"))
):
    from core.models import SubscriptionSource
    service = get_subscription_service()
    source = SubscriptionSource(id=source_id, url="", name=name, enabled=enabled, dedup_enabled=dedup_enabled, interval=interval)
    success = await service.update_source(source)
    if success:
        return MessageResponse(status="success", message="订阅源更新成功")
    raise HTTPException(status_code=400, detail="订阅源更新失败")


@router.delete("/sources/{source_id}", response_model=MessageResponse)
async def delete_source(
    source_id: int,
    current_user: UserWithAuth = Depends(RequirePermission("source:write"))
):
    service = get_subscription_service()
    await service.delete_source(source_id)
    return MessageResponse(status="success", message="订阅源删除成功")


@router.post("/sources/{source_id}/refresh", response_model=RefreshResponse)
async def refresh_source(
    source_id: int,
    current_user: UserWithAuth = Depends(RequirePermission("source:write"))
):
    try:
        service = get_subscription_service()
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
            message=f"刷新订阅源失败: {str(e)}",
            success_count=0,
            fail_count=0
        )


@router.get("/sources/refresh-all", response_model=RefreshResponse)
async def refresh_all_sources(
    current_user: UserWithAuth = Depends(RequirePermission("source:write"))
):
    try:
        service = get_subscription_service()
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
            message=f"刷新所有订阅源失败: {str(e)}",
            success_count=0,
            fail_count=0
        )


@router.get("/validation/config", response_model=ValidationConfigResponse)
async def get_validation_config(
    current_user: UserWithAuth = Depends(RequirePermission("config:read"))
):
    service = get_subscription_service()
    config = await service.get_validation_config()
    return ValidationConfigResponse(**config.model_dump())


@router.get("/sources/{source_id}/info", response_model=dict)
async def get_source_info(
    source_id: int,
    current_user: UserWithAuth = Depends(RequirePermission("source:read"))
):
    service = get_subscription_service()
    info = await service.get_source_info(source_id)
    if "error" in info:
        raise HTTPException(status_code=404, detail=info["error"])
    return info


@router.put("/validation/config", response_model=MessageResponse)
async def update_validation_config(
    enabled: bool = Query(True, description="是否启用验证"),
    interval: int = Query(15, description="验证间隔(分钟)"),
    current_user: UserWithAuth = Depends(RequirePermission("config:write"))
):
    service = get_subscription_service()
    success = await service.update_validation_config(enabled, interval)
    if success:
        return MessageResponse(status="success", message="验证配置更新成功")
    raise HTTPException(status_code=400, detail="验证配置更新失败")
