# -*- coding: utf-8 -*-
"""
Parser Service - Business Logic for Parsing Subscription Data
"""
import asyncio
from typing import List, Dict, Any, Optional
import httpx
import yaml
import base64
import json

from core.models import Proxy


class ParserService:
    async def parse_subscription(self, url: str) -> List[Proxy]:
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.get(url)
                response.raise_for_status()
                content = response.text

            return self._parse_subscription_content(content, url)

        except Exception as e:
            print(f"解析订阅失败: {e}")
            return []

    def _parse_subscription_content(self, content: str, url: str = "") -> List[Proxy]:
        """
        解析订阅内容：先直接探测格式解析，结果为空则尝试 base64 整体解码后再解析一次
        """
        proxies = self._detect_and_parse(content, url)
        if proxies:
            return proxies

        # 尝试 base64 整体解码（去掉空白/换行，容忍缺失的 padding）
        cleaned = "".join(content.split())
        if not cleaned:
            return []
        try:
            decoded = base64.b64decode(cleaned + "=" * (-len(cleaned) % 4)).decode("utf-8")
        except Exception:
            return []

        return self._detect_and_parse(decoded, url)

    def _detect_and_parse(self, content: str, url: str = "") -> List[Proxy]:
        """
        探测订阅内容格式并解析：
        1. 逐行判断协议前缀（vmess/ss/trojan 可混合存在），分派到对应解析器
        2. 尝试按 Clash YAML 解析
        都失败返回 []
        """
        vmess_lines = []
        ss_lines = []
        trojan_lines = []
        for line in content.strip().split("\n"):
            line = line.strip()
            if line.startswith("vmess://"):
                vmess_lines.append(line)
            elif line.startswith("ss://"):
                ss_lines.append(line)
            elif line.startswith("trojan://"):
                trojan_lines.append(line)

        if vmess_lines or ss_lines or trojan_lines:
            proxies = []
            if vmess_lines:
                proxies.extend(self._parse_vmess_links("\n".join(vmess_lines)))
            if ss_lines:
                proxies.extend(self._parse_ss_links("\n".join(ss_lines)))
            if trojan_lines:
                proxies.extend(self._parse_trojan_links("\n".join(trojan_lines)))
            return proxies

        try:
            data = yaml.safe_load(content)
            if isinstance(data, dict) and "proxies" in data:
                return self._parse_clash_format(content, url)
        except Exception:
            pass

        return []

    def _parse_vmess_links(self, content: str) -> List[Proxy]:
        proxies = []
        for line in content.strip().split("\n"):
            line = line.strip()
            if not line.startswith("vmess://"):
                continue
            try:
                json_str = base64.b64decode(line[8:] + "==").decode("utf-8")
                data = json.loads(json_str)

                proxy = Proxy(
                    ip=data.get("add", ""),
                    port=int(data.get("port", 0)),
                    protocol="vmess",
                    name=data.get("ps", ""),
                    uuid=data.get("id", ""),
                    cipher=data.get("scy", "auto"),
                    network=data.get("net", "tcp"),
                    sni=data.get("sni", "") or data.get("peer", ""),
                    source=""
                )
                if proxy.ip and proxy.port:
                    proxies.append(proxy)
            except:
                continue
        return proxies

    def _parse_ss_links(self, content: str) -> List[Proxy]:
        proxies = []
        for line in content.strip().split("\n"):
            line = line.strip()
            if not line.startswith("ss://"):
                continue
            try:
                ss_part = line[5:]
                if "#" in ss_part:
                    ss_part, name = ss_part.split("#", 1)
                    name = name.split("%23")[-1]
                else:
                    name = ""

                decoded = base64.b64decode(ss_part + "==").decode("utf-8")
                if "@" in decoded:
                    cipher_pass, host_port = decoded.rsplit("@", 1)
                    cipher, password = cipher_pass.split(":", 1)
                    host, port = host_port.split(":")
                else:
                    continue

                proxy = Proxy(
                    ip=host,
                    port=int(port),
                    protocol="shadowsocks",
                    name=name,
                    cipher=cipher,
                    password=password,
                    source=""
                )
                proxies.append(proxy)
            except:
                continue
        return proxies

    def _parse_trojan_links(self, content: str) -> List[Proxy]:
        proxies = []
        for line in content.strip().split("\n"):
            line = line.strip()
            if not line.startswith("trojan://"):
                continue
            try:
                url = line[9:]
                if "@" in url:
                    password, rest = url.split("@", 1)
                    if "#" in rest:
                        rest, name = rest.split("#", 1)
                        name = name.split("%23")[-1]
                    else:
                        name = ""

                    if "?" in rest:
                        host_port, params = rest.split("?", 1)
                        if ":" in host_port:
                            host, port = host_port.split(":", 1)
                            port = int(port)
                        else:
                            continue
                        # 解析参数，支持 sni 和 peer
                        sni = ""
                        for param in params.split("&"):
                            if "=" in param:
                                key, value = param.split("=", 1)
                                if key in ("sni", "peer"):
                                    from urllib.parse import unquote
                                    sni = unquote(value)
                    else:
                        if ":" in rest:
                            host, port = rest.split(":", 1)
                            port = int(port)
                        else:
                            continue
                        sni = ""
                else:
                    continue

                proxy = Proxy(
                    ip=host,
                    port=port,
                    protocol="trojan",
                    name=name,
                    password=password,
                    sni=sni,
                    source=""
                )
                proxies.append(proxy)
            except:
                continue
        return proxies

    def _parse_clash_format(self, content: str, source: str = "") -> List[Proxy]:
        proxies = []
        try:
            data = yaml.safe_load(content)
            if "proxies" not in data:
                return []

            for item in data["proxies"]:
                proxy_type = item.get("type", "")
                server = item.get("server", "")
                port = item.get("port", 0)

                if not server or not port:
                    continue

                protocol_map = {
                    "http": "http",
                    "https": "http",
                    "socks5": "socks5",
                    "ss": "shadowsocks",
                    "vmess": "vmess",
                    "trojan": "trojan"
                }

                protocol = protocol_map.get(proxy_type, "http")

                proxy = Proxy(
                    ip=server,
                    port=int(port),
                    protocol=protocol,
                    name=item.get("name", ""),
                    source=source,
                    username=item.get("username", ""),
                    password=item.get("password", ""),
                    uuid=item.get("uuid", ""),
                    cipher=item.get("cipher", ""),
                    network=item.get("network", "tcp"),
                    sni=item.get("sni", "")
                )
                proxies.append(proxy)
        except Exception as e:
            print(f"解析Clash格式失败: {e}")
        return proxies

    def _parse_plain_text_proxies(self, content: str, default_protocol: str = "http") -> List[Proxy]:
        """
        解析纯文本代理列表
        支持格式:
        - protocol://ip:port (如 http://1.2.3.4:8080, socks5://1.2.3.4:1080)
        - ip:port (默认使用 default_protocol)
        """
        proxies = []
        for line in content.strip().split("\n"):
            line = line.strip()
            if not line or line.startswith("#"):
                continue

            try:
                protocol = default_protocol.lower()
                ip = ""
                port = 0

                # 检查是否带协议前缀
                if "://" in line:
                    proto_part, rest = line.split("://", 1)
                    protocol_map = {
                        "http": "http",
                        "https": "https",
                        "socks5": "socks5",
                    }
                    protocol = protocol_map.get(proto_part.lower(), default_protocol)
                    addr_part = rest
                else:
                    addr_part = line

                # 解析 IP 和端口
                if ":" in addr_part:
                    # 处理 IPv6 地址的情况
                    if addr_part.startswith("[") and "]" in addr_part:
                        # IPv6: [::1]:8080
                        ip, port_str = addr_part.rsplit(":", 1)
                        port = int(port_str)
                    elif addr_part.count(":") == 1:
                        # IPv4: 1.2.3.4:8080
                        ip, port_str = addr_part.split(":", 1)
                        port = int(port_str)
                    else:
                        # 可能是 IPv6 没有括号
                        continue
                else:
                    continue

                if ip and port > 0 and port <= 65535:
                    proxy = Proxy(
                        ip=ip,
                        port=port,
                        protocol=protocol,
                        name=f"{protocol.upper()} {ip}:{port}",
                        source="proxy_list"
                    )
                    proxies.append(proxy)
            except Exception:
                continue

        return proxies

    async def parse_proxy_list(self, url: str, default_protocol: str = "http") -> List[Proxy]:
        """
        从代理列表 URL 获取并解析代理
        自动处理 GitHub blob URL 转换为 raw URL
        """
        try:
            # 自动转换 GitHub blob URL 为 raw URL
            processed_url = url
            if "github.com" in url and "/blob/" in url:
                processed_url = url.replace("github.com", "raw.githubusercontent.com").replace("/blob/", "/")

            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.get(processed_url)
                response.raise_for_status()
                content = response.text

            return self._parse_plain_text_proxies(content, default_protocol)
        except Exception as e:
            print(f"解析代理列表失败: {e}")
            return []

    async def get_subscription_info(self, url: str) -> dict:
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.get(url)
                response.raise_for_status()
                content = response.text

            # 复用上面已抓取的内容，避免对同一 URL 抓取两次
            proxies = self._parse_subscription_content(content, url)

            protocol_stats = {}
            country_stats = {}
            sample_proxies = []

            for p in proxies:
                protocol_stats[p.protocol] = protocol_stats.get(p.protocol, 0) + 1
                if p.country:
                    country_stats[p.country] = country_stats.get(p.country, 0) + 1

            for p in proxies[:5]:
                sample_proxies.append({
                    "name": p.name,
                    "ip": p.ip,
                    "port": p.port,
                    "protocol": p.protocol,
                    "country": p.country or "-",
                    "sni": p.sni or "-",
                    "password": p.password[:4] + "****" if p.password else "-",
                    "uuid": p.uuid[:8] + "****" if p.uuid else "-"
                })

            return {
                "url": url,
                "total": len(proxies),
                "protocols": list(set(p.protocol for p in proxies)),
                "protocol_stats": protocol_stats,
                "country_stats": country_stats,
                "sample_proxies": sample_proxies
            }
        except Exception as e:
            return {"error": str(e)}
