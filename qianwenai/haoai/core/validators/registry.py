# -*- coding: utf-8 -*-
"""
Validator Registry

提供协议验证器的统一注册和发现机制。
每种协议验证器在定义时自动注册到此注册表中，
使用时通过协议名称即可查找对应的验证器。
"""
from typing import List, Type, Optional

from core.validators.base import ProtocolValidator


class ValidatorRegistry:
    """
    验证器注册表

    管理所有 ProtocolValidator 子类的注册和查找。
    支持运行时动态注册新的验证器。
    """

    _validators: List[Type[ProtocolValidator]] = []

    @classmethod
    def register(cls, validator: Type[ProtocolValidator]) -> Type[ProtocolValidator]:
        """
        注册验证器

        Args:
            validator: ProtocolValidator 子类

        Returns:
            返回传入的验证器类，支持装饰器用法
        """
        if validator not in cls._validators:
            cls._validators.append(validator)
        return validator

    @classmethod
    def get_validator(cls, protocol: str) -> Optional[Type[ProtocolValidator]]:
        """
        根据协议名称获取对应的验证器

        Args:
            protocol: 协议名称，如 'http', 'socks5', 'trojan'

        Returns:
            对应的验证器类，如未找到则返回 None
        """
        for validator in cls._validators:
            if validator.supports(protocol):
                return validator
        return None

    @classmethod
    def list_validators(cls) -> List[Type[ProtocolValidator]]:
        """获取所有已注册的验证器"""
        return cls._validators.copy()

    @classmethod
    def list_supported_protocols(cls) -> List[str]:
        """获取所有支持的协议列表"""
        protocols = set()
        for validator in cls._validators:
            protocols.update(validator.PROTOCOLS)
        return sorted(protocols)

    @classmethod
    def clear(cls) -> None:
        """清空所有已注册的验证器（主要用于测试）"""
        cls._validators.clear()


# 注册所有内置验证器
def _register_builtin_validators():
    """自动注册项目内置的所有协议验证器"""
    from core.validators.http_validator import HttpValidator
    from core.validators.socks_validator import SocksValidator
    from core.validators.trojan_validator import TrojanValidator
    from core.validators.vmess_validator import VMessValidator
    from core.validators.shadowsocks_validator import ShadowsocksValidator

    ValidatorRegistry.register(HttpValidator)
    ValidatorRegistry.register(SocksValidator)
    ValidatorRegistry.register(TrojanValidator)
    ValidatorRegistry.register(VMessValidator)
    ValidatorRegistry.register(ShadowsocksValidator)


_register_builtin_validators()
