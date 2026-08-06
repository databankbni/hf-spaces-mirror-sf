# -*- coding: utf-8 -*-
"""
Subscription Service - Business Logic for Subscription Management
"""
import asyncio
from datetime import datetime
from typing import List, Optional, Tuple

from core.models import Proxy, SubscriptionSource, ValidationConfig
from db.repositories.proxy_repository import ProxyRepository
from db.repositories.subscription_repository import SubscriptionRepository
from .parser_service import ParserService


class SubscriptionService:
    def __init__(
        self,
        proxy_repository: ProxyRepository,
        subscription_repository: SubscriptionRepository
    ):
        self.proxy_repository = proxy_repository
        self.subscription_repository = subscription_repository
        self.parser = ParserService()

    async def get_all_sources(self) -> List[SubscriptionSource]:
        return await self.subscription_repository.get_all()

    async def get_enabled_sources(self) -> List[SubscriptionSource]:
        return await self.subscription_repository.get_enabled()

    async def add_source(self, source: SubscriptionSource) -> bool:
        return await self.subscription_repository.add(source)

    async def update_source(self, source: SubscriptionSource) -> bool:
        return await self.subscription_repository.update(source)

    async def delete_source(self, source_id: int) -> bool:
        return await self.subscription_repository.delete(source_id)

    async def refresh_source(self, source_id: int) -> Tuple[int, int]:
        sources = await self.subscription_repository.get_all()
        source = next((s for s in sources if s.id == source_id), None)
        if not source:
            return 0, 0

        proxies = await self.parser.parse_subscription(source.url)
        for proxy in proxies:
            proxy.source = source.url

        # 单事务批量插入，按源的去重设置保持与逐条 add_proxy 一致的语义
        success_count = await self.proxy_repository.add_proxies_batch(
            proxies, enable_dedup=source.dedup_enabled
        )
        fail_count = len(proxies) - success_count

        await self.subscription_repository.update_last_update(source_id)
        return success_count, fail_count

    async def refresh_all_sources(self) -> Tuple[int, int]:
        sources = await self.subscription_repository.get_enabled()
        if not sources:
            return 0, 0

        semaphore = asyncio.Semaphore(3)  # 限制并发刷新数，单源失败不影响其他源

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

    async def get_validation_config(self) -> dict:
        return await self.subscription_repository.get_validation_config()

    async def update_validation_config(self, enabled: bool, interval: int) -> bool:
        return await self.subscription_repository.update_validation_config(enabled, interval)

    async def get_source_info(self, source_id: int) -> dict:
        sources = await self.subscription_repository.get_all()
        source = next((s for s in sources if s.id == source_id), None)
        if not source:
            return {"error": "订阅源不存在"}

        return await self.parser.get_subscription_info(source.url)
