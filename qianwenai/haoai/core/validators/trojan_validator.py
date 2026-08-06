# -*- coding: utf-8 -*-
"""
Trojan Protocol Validator

支持 Trojan 代理的连通性验证。
严格双目标测试（与 http/socks 验证器的判定标准对齐）：
经 Trojan 隧道分别请求 gstatic 204 与 httpbin /ip，全部通过才算可用，
响应直接用于构造 verifydata。
"""
import asyncio
import hashlib
import json
import logging
import re
import socket
import ssl
import struct
import time
from typing import Any, Dict, Tuple, Optional

from core.models import Proxy
from core.validators.base import ProtocolValidator

logger = logging.getLogger("proxy_validation")


class _TrojanVerifier:
    """Trojan 协议底层验证实现"""

    TIMEOUT = 8

    # 经隧道访问的严格目标：全部通过才算可用
    # 隧道内为明文 HTTP（Trojan 的 TLS 只覆盖到代理服务器一段）
    # group 内为同义目标：任一通过即可（主目标被限速/不可达时的兜底）
    TARGETS = [
        {
            "host": "www.gstatic.com", "port": 80, "path": "/generate_204",
            "url": "http://www.gstatic.com/generate_204",
            "expect": lambda status, body: status == 204,
        },
        {
            "group": [
                {
                    "host": "httpbin.org", "port": 80, "path": "/ip",
                    "url": "http://httpbin.org/ip",
                    "expect": lambda status, body: status == 200 and "origin" in body,
                    "capture": True,
                },
                {
                    "host": "ipinfo.io", "port": 80, "path": "/json",
                    "url": "http://ipinfo.io/json",
                    "expect": lambda status, body: status == 200 and '"ip"' in body,
                    "capture": True,
                },
            ],
        },
    ]

    @staticmethod
    async def verify(proxy: Proxy) -> Tuple[bool, float, Optional[str], Optional[Dict[str, Any]]]:
        password = proxy.password
        if not password:
            logger.warning(f"[Trojan {proxy.ip}:{proxy.port}] 验证失败 - Trojan代理缺少密码")
            return False, 0, "Trojan代理缺少密码", None

        sni = proxy.sni if proxy.sni else proxy.ip

        loop = asyncio.get_event_loop()
        try:
            return await loop.run_in_executor(
                None,
                _TrojanVerifier._test_sync,
                proxy.ip,
                proxy.port,
                password,
                sni
            )
        except Exception as e:
            return False, 0, f"Trojan验证异常: {str(e)}", None

    @staticmethod
    def _open_tunnel(server: str, port: int, password: str, sni: str,
                     target_host: str, target_port: int, timeout: int) -> ssl.SSLSocket:
        """建立经 Trojan 隧道到 target 的连接（TLS + Trojan 请求头）"""
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        sock.connect((server, port))

        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        context.set_ciphers('DEFAULT:@SECLEVEL=1')

        tls_sock = context.wrap_socket(sock, server_hostname=sni)

        pw_hash = hashlib.sha224(password.encode()).hexdigest()
        addr = target_host.encode()
        trojan_header = pw_hash.encode() + b"\r\n"
        trojan_header += bytes([0x01, 0x03, len(addr)]) + addr + struct.pack('!H', target_port) + b"\r\n"
        tls_sock.sendall(trojan_header)
        return tls_sock

    @staticmethod
    def _fetch(tls_sock: ssl.SSLSocket, host: str, path: str) -> Tuple[int, str]:
        """经隧道发送 HTTP 请求并读取响应，返回 (状态码, 响应体)"""
        http_request = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}\r\n"
            "User-Agent: Mozilla/5.0 (compatible; TrojanTest/1.0)\r\n"
            "Accept: */*\r\n"
            "Accept-Language: en-US,en;q=0.9\r\n"
            "Cache-Control: no-cache\r\n"
            "Connection: close\r\n"
            "\r\n"
        )
        tls_sock.sendall(http_request.encode())

        response = b""
        while True:
            try:
                chunk = tls_sock.recv(4096)
            except socket.timeout:
                break
            if not chunk:
                break
            response += chunk
            if b"\r\n\r\n" in response:
                head, _, body = response.partition(b"\r\n\r\n")
                m = re.search(br"Content-Length:\s*(\d+)", head, re.IGNORECASE)
                if m:
                    if len(body) >= int(m.group(1)):
                        break
                elif b"Transfer-Encoding" not in head:
                    break  # 无消息体（如 204）

        text = response.decode('utf-8', errors='replace')
        if "HTTP/" not in text:
            return 0, text[:200]
        first_line = text.split("\r\n")[0].strip()
        parts = first_line.split()
        status = int(parts[1]) if len(parts) >= 2 and parts[1].isdigit() else 0
        body = text.split("\r\n\r\n", 1)[1] if "\r\n\r\n" in text else ""
        return status, body

    @staticmethod
    def _try_target(server: str, port: int, password: str, sni: str,
                    target: Dict[str, Any], timeout: int) -> Tuple[int, str, Optional[str]]:
        """经隧道请求单个目标，返回 (status, body, error)；error 非空表示本次失败"""
        tls_sock = None
        try:
            tls_sock = _TrojanVerifier._open_tunnel(
                server, port, password, sni, target["host"], target["port"], timeout
            )
            status, body = _TrojanVerifier._fetch(tls_sock, target["host"], target["path"])
            if status == 0:
                return 0, "", f"未收到有效HTTP响应: {target['url']}"
            return status, body, None
        except socket.timeout:
            return 0, "", f"连接超时（{timeout}秒）"
        except ssl.SSLError as e:
            error_msg = str(e)
            if "alert handshake failure" in error_msg.lower():
                return 0, "", "TLS握手失败，SNI不正确或TLS配置不匹配"
            if "certificate" in error_msg.lower():
                return 0, "", f"TLS证书错误: {error_msg}"
            return 0, "", f"TLS错误: {error_msg}"
        except socket.gaierror:
            return 0, "", f"无法解析服务器地址: {server}"
        except ConnectionRefusedError:
            return 0, "", f"连接被拒绝，端口 {port} 可能未开放"
        except ConnectionResetError:
            return 0, "", "连接被重置，密码错误或协议不匹配"
        except Exception as e:
            return 0, "", f"错误: {type(e).__name__}: {e}"
        finally:
            if tls_sock:
                try:
                    tls_sock.close()
                except Exception:
                    pass

    @staticmethod
    def _test_sync(server: str, port: int, password: str, sni: str = None,
                   timeout: int = 8) -> Tuple[bool, float, Optional[str], Optional[Dict[str, Any]]]:
        if sni is None:
            sni = server

        start_time = time.time()
        verifydata: Dict[str, Any] = {}
        for entry in _TrojanVerifier.TARGETS:
            # group 为同义目标组：任一通过即可；普通条目视为单目标组
            alternatives = entry.get("group", [entry])
            last_error = "所有测试目标均未通过"
            for alt in alternatives:
                status, body, error = _TrojanVerifier._try_target(
                    server, port, password, sni, alt, timeout
                )
                if error:
                    last_error = error
                    continue
                if alt["expect"](status, body):
                    verifydata[alt["url"]] = {"status_code": status}
                    if alt.get("capture"):
                        try:
                            verifydata[alt["url"]]["content"] = json.loads(body)
                        except Exception:
                            verifydata[alt["url"]]["content"] = body[:500]
                    break
                last_error = f"测试失败: {alt['url']} 返回 {status}"
            else:
                elapsed = time.time() - start_time
                logger.warning(f"[Trojan {server}:{port}] 验证失败 - {last_error}")
                return False, elapsed, last_error, None

        return True, time.time() - start_time, None, verifydata


class TrojanValidator(ProtocolValidator):
    """Trojan 协议验证器"""

    PROTOCOLS = ('trojan',)

    @classmethod
    def supports(cls, protocol: str) -> bool:
        return protocol.lower() in cls.PROTOCOLS

    @classmethod
    async def validate(cls, proxy: Proxy, test_url: str = None) -> Tuple[bool, float, Optional[str], Optional[Dict[str, Any]]]:
        """验证 Trojan 代理（test_url 参数保留兼容，实际使用内置严格双目标）"""
        return await _TrojanVerifier.verify(proxy)
