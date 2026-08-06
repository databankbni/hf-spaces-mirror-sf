# -*- coding: utf-8 -*-
"""
Shadowsocks Protocol Validator

当前显式不支持自动验证：直接快速失败，不做网络请求。

说明：旧实现把 Shadowsocks 服务器当作 HTTP 代理（http://ip:port）发请求，
真实 SS 服务器并不提供 HTTP CONNECT 语义，该测试几乎必然失败，
只会让 SS 代理永远处于不活跃状态且每轮浪费重验资源。
如需支持 SS，应实现真实协议级探测（AEAD/stream 加密隧道 + 隧道内 HTTP 测试）。
"""
from typing import Any, Dict, Tuple, Optional

from core.models import Proxy
from core.validators.base import ProtocolValidator


class ShadowsocksValidator(ProtocolValidator):
    """Shadowsocks 协议验证器（显式不支持，快速失败）"""

    PROTOCOLS = ('shadowsocks', 'ss')

    @classmethod
    def supports(cls, protocol: str) -> bool:
        return protocol.lower() in cls.PROTOCOLS

    @classmethod
    async def validate(cls, proxy: Proxy, test_url: str = None) -> Tuple[bool, float, Optional[str], Optional[Dict[str, Any]]]:
        return False, 0, "Shadowsocks 协议暂不支持自动验证", None
