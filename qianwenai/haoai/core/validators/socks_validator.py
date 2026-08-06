# -*- coding: utf-8 -*-
"""
SOCKS5 Protocol Validator

复用 HttpValidator 的实现（httpx + socksio，原生异步）：
- 不再使用 requests + pysocks + asyncio.to_thread，
  消除线程堆积与 wait_for 取消后线程泄漏的问题
- 远程 DNS：目标域名经代理解析（socksio 以 domain 形式发送）
"""
from core.validators.http_validator import HttpValidator


class SocksValidator(HttpValidator):
    """SOCKS5 协议验证器（仅替换代理 scheme，其余与 HttpValidator 一致）"""

    PROTOCOLS = ('socks5',)
    PROXY_SCHEME = 'socks5'
