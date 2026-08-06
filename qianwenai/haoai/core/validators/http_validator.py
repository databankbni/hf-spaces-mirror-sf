# -*- coding: utf-8 -*-
"""
HTTP / HTTPS Protocol Validator

严格目标测试（与原 verifydata 严格校验对齐）：
  - https://www.gstatic.com/generate_204 必须返回 204
  - 身份回显目标必须返回 200 且含出口 IP（httpbin /ip 为主，ipinfo.io 兜底，
    防止单点被限速时全池误杀）
全部通过才算可用，响应直接用于构造 verifydata，不再二次请求。
SocksValidator 继承本实现，仅替换代理 scheme。
"""
import inspect
import time
from typing import Any, Dict, List, Tuple, Optional

import httpx

from core.models import Proxy
from core.validators.base import ProtocolValidator

# httpx 0.26 才引入 proxy= 参数（旧版用 proxies=）；
# requirements.txt 锁定 0.25.2，本地/部署环境版本可能不同，按版本特征选择参数名
_PROXY_KWARG = "proxy" if "proxy" in inspect.signature(httpx.AsyncClient.__init__).parameters else "proxies"


class HttpValidator(ProtocolValidator):
    """HTTP/HTTPS 协议验证器"""

    PROTOCOLS = ('http', 'https')
    # httpx 代理 URL 的 scheme；None 表示与 proxy.protocol 相同，子类（如 socks5）覆盖
    PROXY_SCHEME: Optional[str] = None
    CONNECT_TIMEOUT = 5
    READ_TIMEOUT = 8

    # 严格目标：全部通过才认为代理可用（无跨目标 fallback）
    # capture=True 的目标会保存响应内容到 verifydata
    # group 内为同义目标：任一通过即可（主目标被限速/不可达时的兜底）
    TEST_URLS: List[Dict[str, Any]] = [
        {
            "url": "https://www.gstatic.com/generate_204",
            "check": lambda r: r.status_code == 204,
        },
        {
            "group": [
                {
                    "url": "https://httpbin.org/ip",
                    "check": lambda r: r.status_code == 200 and "origin" in r.text,
                    "capture": True,
                },
                {
                    "url": "https://ipinfo.io/json",
                    "check": lambda r: r.status_code == 200 and '"ip"' in r.text,
                    "capture": True,
                },
            ],
        },
    ]

    @classmethod
    def supports(cls, protocol: str) -> bool:
        return protocol.lower() in cls.PROTOCOLS

    @classmethod
    def _build_proxy_url(cls, proxy: Proxy) -> str:
        """构造标准化代理 URL，支持认证；scheme 与代理协议一致（子类可覆盖）"""
        scheme = cls.PROXY_SCHEME or proxy.protocol.lower()
        if proxy.username and proxy.password:
            return f"{scheme}://{proxy.username}:{proxy.password}@{proxy.ip}:{proxy.port}"
        return f"{scheme}://{proxy.ip}:{proxy.port}"

    @staticmethod
    def _capture(resp: httpx.Response) -> Any:
        try:
            return resp.json()
        except Exception:
            return resp.text[:500]

    @classmethod
    async def _check_urls(cls, proxy: Proxy, tests: List[Dict[str, Any]]) -> Tuple[bool, float, Optional[str], Optional[Dict[str, Any]]]:
        """通过代理依次请求给定测试目标，全部通过才成功，并收集 verifydata"""
        start = time.time()
        proxy_url = cls._build_proxy_url(proxy)
        timeout = httpx.Timeout(cls.CONNECT_TIMEOUT, read=cls.READ_TIMEOUT)
        try:
            async with httpx.AsyncClient(
                timeout=timeout,
                verify=False,
                follow_redirects=True,
                **{_PROXY_KWARG: proxy_url}
            ) as client:
                verifydata: Dict[str, Any] = {}
                for test in tests:
                    # group 为同义目标组：任一通过即可；普通条目视为单目标组
                    alternatives = test.get("group", [test])
                    last_error = "所有测试目标均未通过"
                    for alt in alternatives:
                        try:
                            resp = await client.get(alt["url"], timeout=timeout)
                        except Exception as e:
                            last_error = f"测试异常: {alt['url']} {type(e).__name__}"
                            continue
                        if alt["check"](resp):
                            verifydata[alt["url"]] = {"status_code": resp.status_code}
                            if alt.get("capture"):
                                verifydata[alt["url"]]["content"] = cls._capture(resp)
                            break
                        last_error = f"测试失败: {alt['url']} 返回 {resp.status_code}"
                    else:
                        return False, time.time() - start, last_error, None
                return True, time.time() - start, None, verifydata
        except Exception as e:
            return False, time.time() - start, f"验证失败: {type(e).__name__}: {e}", None

    @classmethod
    async def validate(cls, proxy: Proxy, test_url: str = None) -> Tuple[bool, float, Optional[str], Optional[Dict[str, Any]]]:
        """
        验证代理：严格双目标全部通过才算可用，返回 verifydata。

        兼容旧接口：指定单条 test_url 时仅测试该 URL（2xx 即通过），不收集 verifydata。
        """
        if test_url:
            success, latency, error, _ = await cls._check_urls(
                proxy, [{"url": test_url, "check": lambda r: 200 <= r.status_code < 300}]
            )
            return success, latency, error, None
        return await cls._check_urls(proxy, cls.TEST_URLS)

    @classmethod
    async def light_validate(cls, proxy: Proxy) -> Tuple[bool, float, Optional[str]]:
        """轻量检查（稳定代理高频复查用）：仅测试 gstatic 204 单目标"""
        success, latency, error, _ = await cls._check_urls(proxy, cls.TEST_URLS[:1])
        return success, latency, error
