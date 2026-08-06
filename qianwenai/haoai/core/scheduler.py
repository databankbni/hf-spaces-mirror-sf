# -*- coding: utf-8 -*-
"""
代理池管理调度器模块
负责定时执行代理验证、订阅刷新和清理任务
"""
import asyncio
import logging
import time
from datetime import datetime, timedelta
from typing import Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from config import (
    ACTIVE_RECHECK_INTERVAL_MINUTES, ACTIVE_STALE_MINUTES,
    STABLE_CHECK_INTERVAL_SECONDS, STABLE_ROUND_BUDGET_SECONDS, STABLE_PROXY_TIMEOUT,
    STABLE_WINDOW_SECONDS, STABLE_MIN_CHECKS, STABLE_CANDIDATE_LIMIT,
    STABLE_HISTORY_RETENTION_MINUTES, GEOIP_INTERVAL_MINUTES
)
from services.proxy_service import ProxyService, persist_validation_results
from services.validator_service import ValidatorService

logger = logging.getLogger("proxy_validation")


class ProxyScheduler:
    """
    代理池调度器
    管理定时任务的执行，包括代理验证、订阅刷新和清理
    """
    def __init__(self, database):
        self.database = database  # 数据库实例
        self.scheduler = AsyncIOScheduler()  # APScheduler异步调度器
        self._validate_job_id = "validate_proxies"  # 验证任务ID
        self._subscription_job_id = "refresh_subscriptions"  # 订阅刷新任务ID
        self._proxy_list_job_id = "refresh_proxy_lists"  # 代理列表刷新任务ID
        self._geoip_job_id = "enrich_proxy_geo"  # 归属地回填任务ID
        self._stable_task = None  # 稳定代理检查自循环任务
        self.validator = ValidatorService()  # 验证服务

    async def validate_all_proxies(self):
        """
        验证代理的可用性
        定期执行的任务：救活待验证的不活跃代理，并高频复查活跃代理，
        保证 /config/clash 等接口拿到的活跃代理都是最近验证通过的
        """
        print(f"[{datetime.now().isoformat()}] 开始代理验证任务...")

        # 检查验证功能是否启用
        config = await self.database.subscription_repository.get_validation_config()
        if not config.enabled:
            print("  验证功能已禁用，跳过...")
            return

        # 预检：宿主机出口异常时跳过本轮，防止把所有代理误判为不活跃
        if not await self.validator.preflight_check():
            print("  预检失败：宿主机无法访问测试目标，跳过本轮验证")
            return

        # 获取需要验证的代理：
        # 1. 不活跃代理（新代理优先，最多100个），用于救活新入库代理
        # 2. 超过 ACTIVE_STALE_MINUTES 分钟未复查的活跃代理，保证活跃池持续新鲜
        proxies = await self.database.proxy_repository.get_proxies_for_validation(limit=100)
        stale_active = await self.database.proxy_repository.get_stale_active_proxies(
            stale_minutes=ACTIVE_STALE_MINUTES, limit=1000
        )
        proxies = proxies + stale_active

        if not proxies:
            print("  没有需要验证的代理")
            return

        print(f"  本轮共 {len(proxies)} 个代理待验证（含 {len(stale_active)} 个待复查活跃代理）")

        # 执行批量验证
        validated = await self.validator.validate_proxies(proxies)

        # 应用结果并批量回写（单事务分批提交）
        active_count, failed_proxies = await persist_validation_results(
            self.database.proxy_repository, validated
        )

        inactive_count = len(validated) - active_count
        print(f"  已验证 {len(proxies)} 个代理，{active_count} 个活跃，{inactive_count} 个不活跃")
        if failed_proxies:
            logger.info(f"本次验证失败代理 ({inactive_count} 个): {', '.join(failed_proxies)}")

    async def _stable_check_loop(self):
        """
        稳定代理检查自循环：每轮从开始时刻锚定 STABLE_CHECK_INTERVAL_SECONDS。
        轮次被预算截断后立刻对齐下一个锚点（而不是等下一个定时触发点），
        保证有效检查间隔稳定，窗口内才能攒够 STABLE_MIN_CHECKS 次记录
        """
        while True:
            started = datetime.now()
            try:
                config = await self.database.subscription_repository.get_validation_config()
                if config.enabled:
                    await self.validate_stable_candidates()
                else:
                    print("  验证功能已禁用，跳过稳定代理检查")
            except asyncio.CancelledError:
                raise
            except Exception as e:
                print(f"  稳定代理检查任务错误: {e}")
            elapsed = (datetime.now() - started).total_seconds()
            await asyncio.sleep(max(2.0, STABLE_CHECK_INTERVAL_SECONDS - elapsed))

    async def validate_stable_candidates(self):
        """
        稳定代理高频检查（供 /config/clash3）
        通过标准 = 轻量检查（TCP 预检 + gstatic 204 + Google 首页 title 检查）
        单轮有 STABLE_ROUND_BUDGET_SECONDS 秒时间预算：
        - 结果随到随记，预算耗尽时未完成的代理本轮不记录（既不记成功也不记失败）
        - 单代理超时 STABLE_PROXY_TIMEOUT 秒（比主验证严格，防止慢代理拖垮整轮）
        只写历史表，不改 proxies 主表任何字段
        """
        print(f"[{datetime.now().isoformat()}] 开始稳定代理检查任务...")

        # 预检：宿主机出口异常时跳过本轮，防止把所有候选代理误记为失败
        if not await self.validator.preflight_check():
            print("  预检失败：宿主机无法访问测试目标，跳过本轮稳定代理检查")
            return

        repo = self.database.proxy_repository

        # 候选集 = 当前已合格的稳定代理（保持认证）
        #        + 活跃 socks5 挑战者（按历史通过率排序，无历史按 0.5 计，再按检查次数与 score）
        stable = await repo.get_stable_proxies(
            STABLE_WINDOW_SECONDS, STABLE_MIN_CHECKS, STABLE_CANDIDATE_LIMIT
        )
        stable_ids = {p.id for p in stable}
        challengers = []
        remaining = STABLE_CANDIDATE_LIMIT - len(stable)
        if remaining > 0:
            # 多取合格集数量兜底，排除重叠 id 后仍能补足候选上限
            active_socks5, _ = await repo.get_all_proxies(
                skip=0,
                limit=STABLE_CANDIDATE_LIMIT + len(stable),
                is_active=True,
                protocol="socks5",
                sort_by="score",
                sort_order="desc"
            )
            rates = await repo.get_stability_pass_rates(STABLE_HISTORY_RETENTION_MINUTES * 60)
            pool = [p for p in active_socks5 if p.id not in stable_ids]

            def _rank(proxy):
                n, ok = rates.get(proxy.id, (0, 0))
                rate = ok / n if n > 0 else 0.5  # 无历史按 50% 计，给新代理挑战机会
                return (rate, n, proxy.score)

            challengers = sorted(pool, key=_rank, reverse=True)[:remaining]

        candidates = stable + challengers
        if not candidates:
            print("  没有需要稳定性检查的代理")
            return

        print(f"  本轮共 {len(candidates)} 个候选代理（含 {len(stable)} 个已合格稳定代理）")

        # 执行限时批量轻量检查（gstatic 204 + Google 首页 title 检查，两者都过才算通过）
        semaphore = asyncio.Semaphore(50)

        async def _check_one(proxy):
            async with semaphore:
                try:
                    return proxy, await asyncio.wait_for(
                        self.validator.light_check(proxy), timeout=STABLE_PROXY_TIMEOUT
                    )
                except Exception:
                    return proxy, (False, "stability check failed or timeout")

        tasks = [asyncio.ensure_future(_check_one(p)) for p in candidates]
        entries = []
        passed_count = 0
        round_start = time.monotonic()

        for fut in asyncio.as_completed(tasks):
            remaining = STABLE_ROUND_BUDGET_SECONDS - (time.monotonic() - round_start)
            if remaining <= 0:
                break
            try:
                proxy, (success, _) = await asyncio.wait_for(fut, timeout=remaining)
            except Exception:
                break  # 预算耗尽，停止收割本轮结果
            entries.append((proxy.id, datetime.now().isoformat(), 1 if success else 0))
            if success:
                passed_count += 1

        # 取消预算外未完成的验证（本轮不记录）
        abandoned = 0
        for t in tasks:
            if not t.done():
                t.cancel()
                abandoned += 1
        if abandoned:
            await asyncio.gather(*tasks, return_exceptions=True)

        # 批量写入稳定性检查历史
        inserted = await repo.add_stability_checks_batch(entries)

        # 清理超龄历史记录
        cutoff = (datetime.now() - timedelta(minutes=STABLE_HISTORY_RETENTION_MINUTES)).isoformat()
        pruned = await repo.prune_stability_checks(cutoff)

        print(f"  已检查 {len(entries)}/{len(candidates)} 个候选代理，{passed_count} 个通过，"
              f"截断 {abandoned} 个，写入 {inserted} 条历史，清理 {pruned} 条超龄记录")

    async def refresh_all_subscriptions(self):
        """
        刷新所有订阅源
        从配置的订阅链接获取新的代理
        """
        print(f"[{datetime.now().isoformat()}] 开始订阅刷新任务...")

        try:
            from services.subscription_service import SubscriptionService
            service = SubscriptionService(self.database.proxy_repository, self.database.subscription_repository)
            success, fail = await service.refresh_all_sources()
            print(f"  订阅刷新完成：导入 {success} 个，失败 {fail} 个")
            await self._trigger_full_validation(success)
        except Exception as e:
            print(f"  订阅刷新错误：{e}")

    async def refresh_all_proxy_lists(self):
        """
        刷新所有代理列表源
        从配置的代理列表URL获取新的代理
        """
        print(f"[{datetime.now().isoformat()}] 开始代理列表刷新任务...")

        try:
            from services.proxy_list_service import ProxyListService
            service = ProxyListService(self.database.proxy_repository, self.database.proxy_list_repository)
            success, fail = await service.refresh_all_sources()
            print(f"  代理列表刷新完成：导入 {success} 个，跳过/失败 {fail} 个")
            await self._trigger_full_validation(success)
        except Exception as e:
            print(f"  代理列表刷新错误：{e}")

    async def _trigger_full_validation(self, imported_count: int):
        """
        导入新代理后自动触发一轮全量验证。
        复用 ProxyService.start_validation 后台任务（带进度上报与看门狗）：
        - 没有新导入（imported_count=0，均为去重跳过）时不触发
        - 验证功能被禁用时跳过（与定时验证任务行为一致）
        - 已有全量验证在运行时不重复触发（手动 Refresh 与自动触发共用同一状态锁）
        """
        if imported_count <= 0:
            return

        config = await self.database.subscription_repository.get_validation_config()
        if not config.enabled:
            return

        if ProxyService.get_validation_state()["running"]:
            print("  全量验证任务已在运行中，跳过本次自动触发")
            return

        service = ProxyService(self.database.proxy_repository)
        state = await service.start_validation()
        print(f"  导入 {imported_count} 个新代理，已自动触发全量验证（共 {state['total']} 个代理）")

    async def cleanup_low_score_proxies(self):
        """
        清理低分代理
        将评分过低的代理标记为不活跃
        """
        print(f"[{datetime.now().isoformat()}] 开始代理清理任务...")

        removed = await self.database.proxy_repository.deactivate_low_score(min_score=30)
        print(f"  已停用 {removed} 个低分代理")

    async def daily_cleanup_and_validate(self):
        """
        每日清理与重验任务
        - 删除所有不活跃代理
        - 重新验证所有活跃代理并更新状态
        """
        print(f"[{datetime.now().isoformat()}] 开始每日清理与活跃代理重验任务...")

        try:
            # 1. 删除不活跃代理
            deleted = await self.database.proxy_repository.delete_inactive_proxies()
            print(f"  已删除 {deleted} 个不活跃代理")
        except Exception as e:
            print(f"  删除不活跃代理失败: {e}")
            deleted = 0

        try:
            # 2. 重新验证活跃代理（预检失败时跳过，防止把活跃代理误判为不活跃）
            if not await self.validator.preflight_check():
                print("  预检失败：宿主机无法访问测试目标，跳过本轮活跃代理重验")
                return

            active_proxies = await self.database.proxy_repository.get_active_proxies()
            if not active_proxies:
                print("  没有活跃代理需要重验")
                return

            validated = await self.validator.validate_proxies(active_proxies)

            active_count, failed_proxies = await persist_validation_results(
                self.database.proxy_repository, validated
            )

            inactive_count = len(validated) - active_count
            print(f"  已重验 {len(active_proxies)} 个活跃代理，{active_count} 个仍活跃，{inactive_count} 个变为不活跃")
            if failed_proxies:
                logger.info(f"本次重验失败代理 ({inactive_count} 个): {', '.join(failed_proxies)}")
        except Exception as e:
            print(f"  活跃代理重验失败: {e}")

    def _setup_validation_job(self, interval: int = ACTIVE_RECHECK_INTERVAL_MINUTES):
        """
        设置代理验证任务
        """
        # 移除已存在的验证任务
        for job in self.scheduler.get_jobs():
            if job.id == self._validate_job_id:
                job.remove()

        # 添加新的验证任务
        self.scheduler.add_job(
            self.validate_all_proxies,
            IntervalTrigger(minutes=interval),  # 按指定间隔执行
            id=self._validate_job_id,
            name="验证代理可用性",
            replace_existing=True
        )
        print(f"验证任务已设置，每 {interval} 分钟执行一次")

    def _setup_subscription_job(self):
        """
        设置订阅刷新任务
        """
        # 移除已存在的订阅任务
        for job in self.scheduler.get_jobs():
            if job.id == self._subscription_job_id:
                job.remove()

        # 添加新的订阅刷新任务
        self.scheduler.add_job(
            self.refresh_all_subscriptions,
            IntervalTrigger(minutes=15),  # 每15分钟执行一次
            id=self._subscription_job_id,
            name="刷新订阅",
            replace_existing=True
        )
        print("订阅刷新任务已设置，每15分钟执行一次")

    def _setup_proxy_list_job(self):
        """
        设置代理列表刷新任务
        """
        # 移除已存在的代理列表任务
        for job in self.scheduler.get_jobs():
            if job.id == self._proxy_list_job_id:
                job.remove()

        # 添加新的代理列表刷新任务
        self.scheduler.add_job(
            self.refresh_all_proxy_lists,
            IntervalTrigger(minutes=15),  # 每15分钟执行一次
            id=self._proxy_list_job_id,
            name="刷新代理列表",
            replace_existing=True
        )
        print("代理列表刷新任务已设置，每15分钟执行一次")

    async def enrich_proxy_geo(self):
        """
        代理归属地回填任务：解析 country 为空的代理
        mmdb 本地库优先，ip-api.com 批量接口兜底
        """
        print(f"[{datetime.now().isoformat()}] 开始代理归属地回填任务...")
        try:
            from services.geoip_service import GeoIPService
            service = GeoIPService(self.database.proxy_repository)
            result = await service.enrich_missing_proxies()
            if result.get("total_ips", 0) == 0:
                print("  没有待解析归属地的代理")
            else:
                print(f"  归属地回填完成：解析 {result['resolved']}/{result['total_ips']} 个 IP，"
                      f"更新 {result['updated']} 条代理记录")
        except Exception as e:
            print(f"  归属地回填错误: {e}")

    def _setup_geoip_job(self):
        """
        设置代理归属地回填任务
        """
        # 移除已存在的归属地回填任务
        for job in self.scheduler.get_jobs():
            if job.id == self._geoip_job_id:
                job.remove()

        # 添加新的归属地回填任务
        self.scheduler.add_job(
            self.enrich_proxy_geo,
            IntervalTrigger(minutes=GEOIP_INTERVAL_MINUTES),
            id=self._geoip_job_id,
            name="代理归属地回填",
            replace_existing=True
        )
        print(f"归属地回填任务已设置，每 {GEOIP_INTERVAL_MINUTES} 分钟执行一次")

    def start(self):
        """
        启动调度器
        """
        # 添加清理任务（每小时执行一次）
        self.scheduler.add_job(
            self.cleanup_low_score_proxies,
            IntervalTrigger(hours=1),
            id="cleanup_proxies",
            name="清理低分代理",
            replace_existing=True
        )

        # 添加每日清理与活跃代理重验任务（每24小时执行一次）
        self.scheduler.add_job(
            self.daily_cleanup_and_validate,
            IntervalTrigger(hours=24),
            id="daily_cleanup_and_validate",
            name="每日删除不活跃代理并重验活跃代理",
            replace_existing=True
        )
        print("每日清理与重验任务已设置，每24小时执行一次")

        # 设置验证、订阅、代理列表和归属地回填任务
        self._setup_validation_job()
        self._setup_subscription_job()
        self._setup_proxy_list_job()
        self._setup_geoip_job()

        # 启动调度器
        self.scheduler.start()

        # 稳定代理检查用自循环任务（锚定间隔+轮次截断），不用定时触发，
        # 避免轮次超时被 max_instances 跳票导致有效间隔劣化
        self._stable_task = asyncio.create_task(self._stable_check_loop())
        print(f"稳定代理检查任务已启动，锚定每 {STABLE_CHECK_INTERVAL_SECONDS} 秒一轮")
        print("调度器已启动")

    def stop(self):
        """
        停止调度器
        """
        # 取消稳定代理检查自循环任务
        task = getattr(self, "_stable_task", None)
        if task:
            task.cancel()
        self.scheduler.shutdown()
        print("调度器已停止")
