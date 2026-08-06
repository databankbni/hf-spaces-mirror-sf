# -*- coding: utf-8 -*-
"""
Validator Service - Proxy Validation using Modular Protocol Validators

Uses ValidatorRegistry to dynamically route validation to the appropriate
protocol-specific validator. Each protocol has its own file in core/validators/.

验证链路：TCP 端口预检 -> 协议验证器严格双目标测试（响应即 verifydata）。
稳定代理高频复查走 light_check 轻量路径（单目标 + Google title）。
"""
import asyncio
import json
import logging
import os
import re
import time
from typing import List, Dict, Any, Tuple, Optional

import httpx

from core.models import Proxy
from core.validators.registry import ValidatorRegistry

# 配置验证日志
os.makedirs("logs", exist_ok=True)
_validation_logger = logging.getLogger("proxy_validation")
_validation_logger.setLevel(logging.INFO)

# 避免重复添加 handler
if not _validation_logger.handlers:
    _file_handler = logging.FileHandler("logs/validation.log", encoding="utf-8")
    _file_handler.setLevel(logging.INFO)
    _formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    _file_handler.setFormatter(_formatter)
    _validation_logger.addHandler(_file_handler)

    # 同时输出到控制台
    _console_handler = logging.StreamHandler()
    _console_handler.setLevel(logging.INFO)
    _console_handler.setFormatter(_formatter)
    _validation_logger.addHandler(_console_handler)


class ValidatorService:
    """Proxy validator service using modular protocol validators"""
    TEST_URL = "http://www.gstatic.com/generate_204"
    TIMEOUT = 8
    # 单个代理验证的硬超时（秒）：防止挂死的验证任务永久阻塞批量验证
    HARD_TIMEOUT = 60
    # clash3 附加验证：通过代理访问 Google 首页并提取 <title>
    GOOGLE_TEST_URL = "https://www.google.com/"
    GOOGLE_CHECK_TIMEOUT = 8
    # 预检目标：宿主机直连任一可达即认为出口网络正常
    PREFLIGHT_URLS = (
        "https://www.gstatic.com/generate_204",
        "https://httpbin.org/ip",
        "https://ipinfo.io/json",
        "http://httpbin.org/ip",
    )
    PREFLIGHT_TIMEOUT = 5
    # 协议验证器的整体超时（秒）：兜底 httpx 未覆盖的等待阶段
    # （如 socks5 服务器接受连接但对 CONNECT 请求永不响应的黑洞场景，
    #  实测该阶段不受 httpx connect/read 超时约束，可无限挂起）
    VALIDATE_TIMEOUT = 45
    # 轻量检查各阶段超时（秒）
    LIGHT_VALIDATE_TIMEOUT = 15

    def __init__(self, validation_tier: str = 'auto'):
        """
        Initialize validator service

        Args:
            validation_tier: Currently only 'legacy'/'auto' is supported,
                             which uses the modular protocol validators.
        """
        self.validation_tier = 'legacy'
        self._validation_stats = {
            'tier_used': self.validation_tier,
            'total_validations': 0,
            'successful_validations': 0
        }

    async def _tcp_check(self, proxy: Proxy, timeout: float = 2.0) -> bool:
        """快速 TCP 端口探测，避免对端口不可达的代理执行完整 HTTP/SOCKS 验证。"""
        try:
            await asyncio.wait_for(
                asyncio.open_connection(proxy.ip, proxy.port),
                timeout=timeout
            )
            return True
        except Exception:
            return False

    async def preflight_check(self) -> bool:
        """
        验证前预检：宿主机直连测试目标，任一可达即返回 True。
        全部不可达说明宿主机出口网络异常（或测试目标整体不可用），
        此时应跳过本轮验证，避免把所有代理误判为不活跃（全池误杀）。
        """
        timeout = httpx.Timeout(self.PREFLIGHT_TIMEOUT)
        try:
            async with httpx.AsyncClient(
                timeout=timeout, verify=False, follow_redirects=True
            ) as client:
                for url in self.PREFLIGHT_URLS:
                    try:
                        resp = await client.get(url)
                        _validation_logger.info(f"预检通过: {url} 返回 {resp.status_code}")
                        return True
                    except Exception:
                        continue
        except Exception:
            pass
        _validation_logger.error(
            "预检失败：宿主机直连所有测试目标均不可达，本轮验证应跳过（防止全池误杀）"
        )
        return False

    async def test_connectivity(self, proxy: Proxy) -> Tuple[bool, float, Optional[str], Optional[Dict[str, Any]]]:
        """Test proxy connectivity using the modular protocol validator"""
        proxy_id = f"{proxy.protocol}://{proxy.ip}:{proxy.port}"
        try:
            # 先快速探测端口是否开放，端口都不通直接判失败
            if not await self._tcp_check(proxy):
                return False, 0, "TCP 端口不可达", None

            validator = ValidatorRegistry.get_validator(proxy.protocol)
            if validator is None:
                error = f"不支持的协议: {proxy.protocol}"
                _validation_logger.warning(f"[{proxy_id}] 验证失败 - {error}")
                return False, 0, error, None

            # 验证器执行严格双目标测试，响应即 verifydata
            # wait_for 兜底：socks 协商等 httpx 未覆盖的等待阶段可能无限挂起
            is_valid, latency, error_msg, verifydata = await asyncio.wait_for(
                validator.validate(proxy), timeout=self.VALIDATE_TIMEOUT
            )
            self._update_stats(is_valid)
            if not is_valid and error_msg:
                _validation_logger.warning(f"[{proxy_id}] 验证失败 - {error_msg}")
            return is_valid, latency, error_msg, verifydata

        except asyncio.TimeoutError:
            self._update_stats(False)
            _validation_logger.warning(f"[{proxy_id}] 验证失败 - 连接超时")
            return False, 0, "连接超时", None
        except Exception as e:
            self._update_stats(False)
            _validation_logger.error(f"[{proxy_id}] 验证异常 - {type(e).__name__}: {e}")
            return False, 0, str(e), None

    @staticmethod
    def _build_proxy_url(proxy: Proxy) -> str:
        """构造带认证信息的代理 URL"""
        if proxy.username and proxy.password:
            return f"{proxy.protocol}://{proxy.username}:{proxy.password}@{proxy.ip}:{proxy.port}"
        return f"{proxy.protocol}://{proxy.ip}:{proxy.port}"

    async def check_google_title(self, proxy: Proxy) -> Tuple[bool, str]:
        """
        clash3 附加验证：通过代理访问 Google 首页，
        响应 200 且能提取到非空 <title> 才算通过。
        返回 (是否通过, title 或错误描述)
        """
        proxy_url = self._build_proxy_url(proxy)
        timeout = httpx.Timeout(self.GOOGLE_CHECK_TIMEOUT)
        try:
            # 兼容不同 httpx 版本：新版用 proxy=，旧版用 proxies=
            client_kwargs = {
                "timeout": timeout,
                "verify": False,
                "follow_redirects": True,
                "proxy": proxy_url,
            }
            try:
                client = httpx.AsyncClient(**client_kwargs)
            except TypeError as e:
                if "proxy" in str(e):
                    client_kwargs.pop("proxy", None)
                    client_kwargs["proxies"] = proxy_url
                    client = httpx.AsyncClient(**client_kwargs)
                else:
                    raise

            async with client:
                resp = await client.get(self.GOOGLE_TEST_URL, timeout=timeout)
                match = re.search(r"<title[^>]*>(.*?)</title>", resp.text, re.IGNORECASE | re.DOTALL)
                title = match.group(1).strip() if match else ""
                if resp.status_code == 200 and title:
                    return True, title
                return False, f"HTTP {resp.status_code}，未获取到有效 title"
        except Exception as e:
            _validation_logger.warning(
                f"[{proxy.protocol}://{proxy.ip}:{proxy.port}] Google title 检查失败 - {type(e).__name__}: {e}"
            )
            return False, f"{type(e).__name__}: {e}"

    async def light_check(self, proxy: Proxy) -> Tuple[bool, str]:
        """
        轻量检查（稳定代理高频复查专用）：
        TCP 预检 + 验证器单目标轻量测试 + Google 首页 title 检查。
        相比完整 validate_proxy 省去 httpbin 请求与 verifydata 构造。
        返回 (是否通过, google title 或错误描述)
        """
        if not await self._tcp_check(proxy):
            return False, "TCP 端口不可达"

        validator = ValidatorRegistry.get_validator(proxy.protocol)
        if validator is None:
            return False, f"不支持的协议: {proxy.protocol}"

        try:
            success, _, error = await asyncio.wait_for(
                validator.light_validate(proxy), timeout=self.LIGHT_VALIDATE_TIMEOUT
            )
        except TimeoutError:
            return False, f"轻量检查超时（{self.LIGHT_VALIDATE_TIMEOUT}s）"
        if not success:
            return False, error or "轻量检查未通过"

        try:
            google_ok, title = await asyncio.wait_for(
                self.check_google_title(proxy), timeout=self.GOOGLE_CHECK_TIMEOUT + 2
            )
        except TimeoutError:
            return False, f"Google title 检查超时（{self.GOOGLE_CHECK_TIMEOUT + 2}s）"
        if not google_ok:
            return False, f"Google title 检查未通过: {title}"
        return True, title

    async def validate_proxy(self, proxy: Proxy) -> Tuple[bool, float, Dict[str, Any]]:
        """验证单个代理（带硬超时，保证任何情况下都会返回）"""
        start_time = time.time()
        try:
            return await asyncio.wait_for(
                self._validate_proxy(proxy), timeout=self.HARD_TIMEOUT
            )
        except TimeoutError:
            # 链路内的超时都是单次网络操作级别（connect/read），
            # 半开连接或滴漏式发包的代理可使其无限挂起；
            # 硬超时兜底，超过即判定失败，避免批量验证被单个任务永久卡住
            proxy_id = f"{proxy.protocol}://{proxy.ip}:{proxy.port}"
            _validation_logger.warning(
                f"[{proxy_id}] 验证失败 - 超过硬超时（{self.HARD_TIMEOUT}s），强制判失败"
            )
            details = {
                "latency": 0,
                "error": f"验证超过硬超时（{self.HARD_TIMEOUT}s）",
                "test_url": self.TEST_URL,
                "validation_tier": "legacy",
                "verifydata": "",
                "score": 0,
                "alive": False,
            }
            return False, time.time() - start_time, details

    async def _validate_proxy(self, proxy: Proxy) -> Tuple[bool, float, Dict[str, Any]]:
        """Proxy validation with detailed results"""
        start_time = time.time()
        success, latency, error, verifydata = await self.test_connectivity(proxy)
        elapsed = time.time() - start_time

        score = 0
        if success:
            score = max(0, 100 - (latency - 1) * 10) if latency > 1 else 100

        details = {
            "latency": latency,
            "error": error,
            "test_url": self.TEST_URL,
            "validation_tier": "legacy",
            # 验证数据由验证器在测试过程中收集，成功时保存，失败时为空
            "verifydata": json.dumps(verifydata, ensure_ascii=False, default=str) if (success and verifydata) else "",
            "score": score,
            "alive": success,
        }
        return success, elapsed, details

    def _update_stats(self, is_successful: bool) -> None:
        """Update validation statistics"""
        self._validation_stats['total_validations'] += 1
        if is_successful:
            self._validation_stats['successful_validations'] += 1

    def get_validation_stats(self) -> Dict[str, Any]:
        """Get current validation statistics"""
        stats = self._validation_stats.copy()
        if stats['total_validations'] > 0:
            stats['success_rate'] = stats['successful_validations'] / stats['total_validations']
        else:
            stats['success_rate'] = 0.0
        return stats

    async def validate_proxies(self, proxies: List[Proxy]) -> List[Tuple[Proxy, bool, float, Dict[str, Any]]]:
        """Batch validation with bounded concurrent execution"""
        semaphore = asyncio.Semaphore(50)  # 限制并发，避免大批量时同时打出过多连接

        async def _validate(proxy: Proxy):
            async with semaphore:
                return await self.validate_proxy(proxy)

        tasks = [_validate(proxy) for proxy in proxies]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        output = []
        for proxy, result in zip(proxies, results):
            if isinstance(result, Exception):
                proxy_id = f"{proxy.protocol}://{proxy.ip}:{proxy.port}"
                _validation_logger.error(f"[{proxy_id}] 批量验证异常 - {type(result).__name__}: {result}")
                output.append((proxy, False, 0, {"error": str(result), "score": 0, "validation_tier": "legacy"}))
            else:
                output.append((proxy, *result))

        # 统计由 test_connectivity 逐条记录，此处不再重复累加
        return output
