# -*- coding: utf-8 -*-
"""
Validators package - Modular Proxy Validation

This package provides protocol-specific proxy validators with a unified interface.
Each protocol has its own file:
  - http_validator.py      : HTTP / HTTPS
  - socks_validator.py     : SOCKS5
  - trojan_validator.py    : Trojan
  - vmess_validator.py     : VMess
  - shadowsocks_validator.py : Shadowsocks / SS

Usage:
    from core.validators.registry import ValidatorRegistry

    # Get validator by protocol name
    validator = ValidatorRegistry.get_validator('trojan')
    is_valid, latency, error, verifydata = await validator.validate(proxy)

    # List all supported protocols
    print(ValidatorRegistry.list_supported_protocols())
"""

from .base import ProtocolValidator
from .registry import ValidatorRegistry

from .http_validator import HttpValidator
from .socks_validator import SocksValidator
from .trojan_validator import TrojanValidator
from .vmess_validator import VMessValidator
from .shadowsocks_validator import ShadowsocksValidator

__all__ = [
    'ProtocolValidator',
    'ValidatorRegistry',
    'HttpValidator',
    'SocksValidator',
    'TrojanValidator',
    'VMessValidator',
    'ShadowsocksValidator',
]
