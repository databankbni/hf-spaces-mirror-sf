# -*- coding: utf-8 -*-
"""
Proxy List Service - Business Logic for Proxy List Source Management
"""
import asyncio
from datetime import datetime
from typing import List, Tuple

from core.models import Proxy, ProxyListSource
from db.repositories.proxy_repository import ProxyRepository
from db.repositories.proxy_list_repository import ProxyListRepository
from .parser_service import ParserService


class ProxyListService:
    def __init__(
        self,
        proxy_repository: ProxyRepository,
        proxy_list_repository: ProxyListRepository
    ):
        self.proxy_repository = proxy_repository
        self.proxy_list_repository = proxy_list_repository
        self.parser = ParserService()

    async def get_all_sources(self) -> List[ProxyListSource]:
        return await self.proxy_list_repository.get_all()

    async def get_enabled_sources(self) -> List[ProxyListSource]:
        return await self.proxy_list_repository.get_enabled()

    async def add_source(self, source: ProxyListSource) -> bool:
        return await self.proxy_list_repository.add(source)

    async def update_source(self, source: ProxyListSource) -> bool:
        return await self.proxy_list_repository.update(source)

    async def delete_source(self, source_id: int) -> bool:
        return await self.proxy_list_repository.delete(source_id)

    async def refresh_source(self, source_id: int) -> Tuple[int, int]:
        """
        刷新单个代理列表源
        返回 (success_count, fail_count)
        """
        sources = await self.proxy_list_repository.get_all()
        source = next((s for s in sources if s.id == source_id), None)
        if not source:
            return 0, 0

        proxies = await self.parser.parse_proxy_list(source.url, source.protocol)
        for proxy in proxies:
            proxy.source = source.url

        # 单事务批量插入，按源的去重设置保持与逐条 add_proxy 一致的语义
        success_count = await self.proxy_repository.add_proxies_batch(
            proxies, enable_dedup=source.dedup_enabled
        )
        fail_count = len(proxies) - success_count

        await self.proxy_list_repository.update_last_update(source_id)
        return success_count, fail_count

    async def refresh_all_sources(self) -> Tuple[int, int]:
        """
        并发刷新所有启用的代理列表源（Semaphore 限流，单源失败不影响其他源）
        返回 (total_success, total_fail)
        """
        sources = await self.proxy_list_repository.get_enabled()
        if not sources:
            return 0, 0

        semaphore = asyncio.Semaphore(3)  # 限制并发刷新数

        async def _refresh_one(source) -> Tuple[int, int]:
            async with semaphore:
                try:
                    return await self.refresh_source(source.id)
                except Exception:
                    return 0, 0

        results = await asyncio.gather(*[_refresh_one(source) for source in sources])
        total_success = sum(success for success, _ in results)
        total_fail = sum(fail for _, fail in results)
        return total_success, total_fail
