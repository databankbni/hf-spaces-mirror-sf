# -*- coding: utf-8 -*-
"""
Proxy Service - Business Logic for Proxy Management
"""
import asyncio
from datetime import datetime
from typing import List, Optional, Tuple

from core.models import Proxy
from db.repositories.proxy_repository import ProxyRepository
from .validator_service import ValidatorService

# Module-level validation state (persists across service instances)
_validation_state = {
    "running": False,
    "total": 0,
    "completed": 0,
    "active": 0,
    "inactive": 0,
    "message": "",
    "started_at": None,
    "finished_at": None,
}


def apply_validation_result(proxy: Proxy, success: bool, details: dict) -> None:
    """按验证结果更新代理对象字段（所有验证场景的统一入口）"""
    proxy.score = details.get("score", 0)
    proxy.is_active = success
    proxy.speed = details.get("latency", 0)
    proxy.last_check_time = datetime.now()

    if success:
        proxy.success_count = (proxy.success_count or 0) + 1
        proxy.last_success_time = datetime.now()
        # 验证成功时保存响应数据，失败时清空
        proxy.verifydata = details.get("verifydata", "")
    else:
        proxy.fail_count = (proxy.fail_count or 0) + 1
        proxy.verifydata = ""


async def persist_validation_results(
    repository: ProxyRepository,
    validated: List[Tuple[Proxy, bool, float, dict]],
    flush_size: int = 200
) -> Tuple[int, List[str]]:
    """
    应用整批验证结果并按 flush_size 单事务批量回写数据库。
    validated: [(proxy, success, elapsed, details), ...]
    返回 (活跃数, 失败代理描述列表)
    """
    active_count = 0
    failed: List[str] = []
    pending: List[Proxy] = []

    async def _flush():
        if pending:
            batch = list(pending)
            pending.clear()
            await repository.update_proxies_batch(batch)

    for proxy, success, _elapsed, details in validated:
        apply_validation_result(proxy, success, details)
        if success:
            active_count += 1
        else:
            failed.append(f"{proxy.protocol}://{proxy.ip}:{proxy.port} ({details.get('error', '未知错误')})")
        pending.append(proxy)
        if len(pending) >= flush_size:
            await _flush()
    await _flush()

    return active_count, failed


class ProxyService:
    # 全量验证的并发度：_run_validation 的 Semaphore 与后台看门狗超时估算共用
    VALIDATE_CONCURRENCY = 20
    # 验证结果批量回写的事务大小（进度内存计数仍逐条更新）
    UPDATE_FLUSH_SIZE = 200

    def __init__(self, repository: ProxyRepository):
        self.repository = repository
        self.validator = ValidatorService()

    async def get_random_proxy(self, limit: int = 10) -> List[Proxy]:
        return await self.repository.get_random_active(limit=limit)

    async def get_proxy_list(
        self,
        skip: int = 0,
        limit: int = 20,
        is_active: Optional[bool] = None,
        country: Optional[str] = None,
        source: Optional[str] = None,
        name: Optional[str] = None,
        protocol: Optional[str] = None,
        sort_by: Optional[str] = None,
        sort_order: Optional[str] = "desc",
        speed_min: Optional[float] = None,
        speed_max: Optional[float] = None,
        max_age_minutes: Optional[int] = None
    ) -> Tuple[List[Proxy], int]:
        return await self.repository.get_all_proxies(
            skip=skip,
            limit=limit,
            is_active=is_active,
            country=country,
            source=source,
            name=name,
            protocol=protocol,
            sort_by=sort_by,
            sort_order=sort_order,
            speed_min=speed_min,
            speed_max=speed_max,
            max_age_minutes=max_age_minutes
        )

    async def get_verified_proxies(self, limit: int = 10) -> List[Proxy]:
        return await self.repository.get_verified_proxies(limit=limit)

    async def get_all_verified_proxies(self) -> List[Proxy]:
        return await self.repository.get_all_verified_proxies()

    async def get_stats(self) -> dict:
        return await self.repository.get_stats()

    async def add_proxy(self, proxy: Proxy) -> bool:
        return await self.repository.add_proxy(proxy, enable_dedup=True)

    async def update_proxy(self, proxy: Proxy) -> bool:
        return await self.repository.update_proxy(proxy)

    async def delete_proxy(self, ip: str, port: int, protocol: str = "") -> bool:
        return await self.repository.delete_proxy(ip, port, protocol)

    async def delete_all_proxies(self) -> int:
        return await self.repository.delete_all_proxies()

    async def delete_inactive_proxies(self) -> int:
        return await self.repository.delete_inactive_proxies()

    async def validate_all_pending(self, limit: int = 100) -> dict:
        """验证待验证的不活跃代理（limit 限制）"""
        proxies = await self.repository.get_proxies_for_validation(limit=limit)
        return await self._run_validation(proxies)

    async def validate_all(self) -> dict:
        """验证数据库中所有代理，使用 Semaphore 限制并发数避免资源耗尽"""
        proxies = await self.repository.get_all_proxies_for_validation()
        return await self._run_validation(proxies)

    async def start_validation(self):
        """启动全量验证任务（后台运行）"""
        global _validation_state
        if _validation_state["running"]:
            return _validation_state

        _validation_state["running"] = True
        _validation_state["total"] = 0
        _validation_state["completed"] = 0
        _validation_state["active"] = 0
        _validation_state["inactive"] = 0
        _validation_state["message"] = "准备中..."
        _validation_state["started_at"] = datetime.now().isoformat()
        _validation_state["finished_at"] = None

        try:
            proxies = await self.repository.get_all_proxies_for_validation()
        except Exception:
            # 取代理列表失败时必须复位，否则 running 永远为 True，验证功能被锁死
            _validation_state["running"] = False
            _validation_state["finished_at"] = datetime.now().isoformat()
            _validation_state["message"] = "获取代理列表失败"
            raise
        _validation_state["total"] = len(proxies)
        _validation_state["message"] = f"开始验证 {len(proxies)} 个代理..."

        # Fire-and-forget background task
        asyncio.create_task(self._run_validation_background(proxies))
        return _validation_state

    @staticmethod
    def get_validation_state() -> dict:
        """获取当前验证状态"""
        global _validation_state
        return _validation_state.copy()

    async def _run_validation_background(self, proxies: List[Proxy]):
        """后台执行验证（由 start_validation 触发）"""
        global _validation_state
        try:
            # 看门狗：单个代理已有硬超时（ValidatorService.HARD_TIMEOUT），
            # 这里再兜底整个批次，确保任何情况下 running 都会复位，
            # 前端不会永远卡在 "Validating..." 且无法发起新验证
            overall_timeout = max(600, (len(proxies) // self.VALIDATE_CONCURRENCY + 1) * 90)
            result = await asyncio.wait_for(
                self._run_validation(proxies, update_progress=True),
                timeout=overall_timeout
            )
            _validation_state["message"] = result.get("message") or (
                f"验证完成：{result['active']} 个活跃，{result['inactive']} 个不活跃"
            )
            _validation_state["active"] = result["active"]
            _validation_state["inactive"] = result["inactive"]
        except TimeoutError:
            _validation_state["message"] = "验证整体超时，已强制结束"
        except Exception as e:
            _validation_state["message"] = f"验证失败: {str(e)}"
        finally:
            _validation_state["running"] = False
            _validation_state["finished_at"] = datetime.now().isoformat()

    async def _run_validation(self, proxies: List[Proxy], update_progress: bool = False) -> dict:
        """执行验证并批量回写数据库的通用逻辑"""
        if not proxies:
            return {"total": 0, "validated": 0, "active": 0, "inactive": 0}

        # 预检：宿主机出口异常时跳过本轮，防止把所有代理误判为不活跃
        if not await self.validator.preflight_check():
            return {
                "total": len(proxies),
                "validated": 0,
                "active": 0,
                "inactive": 0,
                "message": "预检失败：宿主机无法访问测试目标，已跳过本轮验证"
            }

        semaphore = asyncio.Semaphore(self.VALIDATE_CONCURRENCY)

        async def _validate_one(proxy: Proxy):
            async with semaphore:
                try:
                    return proxy, await self.validator.validate_proxy(proxy)
                except Exception as e:
                    return proxy, (False, 0, {"error": str(e), "score": 0, "validation_tier": "legacy"})

        pending_updates: List[Proxy] = []

        async def _flush_updates():
            """将累积的验证结果在单事务内批量回写"""
            if not pending_updates:
                return
            batch = list(pending_updates)
            pending_updates.clear()
            await self.repository.update_proxies_batch(batch)

        tasks = [_validate_one(proxy) for proxy in proxies]

        active_count = 0
        inactive_count = 0
        completed = 0

        # Use as_completed so progress updates in real-time as each proxy finishes
        for coro in asyncio.as_completed(tasks):
            try:
                result = await coro
            except Exception:
                completed += 1
                continue

            proxy, (success, elapsed, details) = result
            if success:
                active_count += 1
            else:
                inactive_count += 1
            completed += 1

            # 累积到一定批量后单事务回写，保证内存计数和数据库状态同步
            apply_validation_result(proxy, success, details)
            pending_updates.append(proxy)
            if len(pending_updates) >= self.UPDATE_FLUSH_SIZE:
                await _flush_updates()

            if update_progress:
                global _validation_state
                _validation_state["completed"] = completed
                _validation_state["active"] = active_count
                _validation_state["inactive"] = inactive_count
                if completed % 50 == 0 or completed == len(proxies):
                    _validation_state["message"] = f"已验证 {completed}/{len(proxies)}..."

        # 回写剩余不足一批的结果
        await _flush_updates()

        return {
            "total": len(proxies),
            "validated": completed,
            "active": active_count,
            "inactive": inactive_count
        }

    async def cleanup_low_score(self, min_score: int = 30) -> int:
        return await self.repository.deactivate_low_score(min_score)

    async def import_from_proxy_list(self, url: str, default_protocol: str = "http", enable_dedup: bool = True) -> dict:
        """
        从代理列表 URL 导入代理
        返回导入结果的统计信息
        """
        from .parser_service import ParserService
        parser = ParserService()

        proxies = await parser.parse_proxy_list(url, default_protocol)
        if not proxies:
            return {"total": 0, "success": 0, "fail": 0, "message": "未找到任何代理"}

        for proxy in proxies:
            proxy.source = url

        # 单事务批量插入，去重语义与逐条 add_proxy 一致
        success_count = await self.repository.add_proxies_batch(proxies, enable_dedup=enable_dedup)
        fail_count = len(proxies) - success_count

        return {
            "total": len(proxies),
            "success": success_count,
            "fail": fail_count,
            "message": f"成功导入 {success_count} 个代理，失败 {fail_count} 个"
        }
