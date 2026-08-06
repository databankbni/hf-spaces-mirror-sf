# -*- coding: utf-8 -*-
"""
Protocol Validator Base Class

定义所有协议验证器的统一接口，确保每种协议验证器遵循相同的契约。
"""
from abc import ABC, abstractmethod
from typing import Any, Dict, Tuple, Optional

from core.models import Proxy


class ProtocolValidator(ABC):
    """
    协议验证器抽象基类

    所有协议验证器必须继承此类，并实现 supports 和 validate 方法。
    """

    PROTOCOLS: Tuple[str, ...] = ()

    @classmethod
    @abstractmethod
    def supports(cls, protocol: str) -> bool:
        """
        判断是否支持指定协议

        Args:
            protocol: 协议名称，如 'http', 'socks5', 'trojan'

        Returns:
            是否支持该协议
        """
        pass

    @classmethod
    @abstractmethod
    async def validate(cls, proxy: Proxy, test_url: str = None) -> Tuple[bool, float, Optional[str], Optional[Dict[str, Any]]]:
        """
        验证代理是否可用

        Args:
            proxy: Proxy 对象
            test_url: 测试 URL，如未提供则使用默认测试目标

        Returns:
            (是否成功, 延迟(秒), 错误信息, 验证数据)
            - 成功时错误信息为 None，验证数据为 {测试URL: {"status_code": int, ...}}
            - 失败时返回具体的错误描述，验证数据为 None
        """
        pass

    @classmethod
    async def light_validate(cls, proxy: Proxy) -> Tuple[bool, float, Optional[str]]:
        """
        轻量检查（稳定代理高频复查用）：默认回退到完整 validate。
        子类可覆盖为单目标快速测试以降低请求开销。

        Returns:
            (是否成功, 延迟(秒), 错误信息)
        """
        success, latency, error, _ = await cls.validate(proxy)
        return success, latency, error
