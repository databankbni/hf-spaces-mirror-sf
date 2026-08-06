# -*- coding: utf-8 -*-
"""
Clash/V2Ray Configuration Generator
"""
import yaml
import uuid
from typing import List, Dict, Any

from .models import Proxy


class ConfigGenerator:

    # ---------- Clash 默认规则 ----------
    _CLASH_PRIVATE_CIDR = [
        "192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12",
        "127.0.0.0/8", "100.64.0.0/10", "::1/128",
        "fc00::/7", "fe80::/10", "fd00::/8"
    ]

    _CLASH_DIRECT_DOMAINS = [
        "taobao.com", "tmall.com", "jd.com", "baidu.com", "qq.com",
        "weibo.com", "zhihu.com", "douyin.com", "bilibili.com", "youku.com",
        "iqiyi.com", "sina.com", "sohu.com", "163.com", "xinhuanet.com",
        "gov.cn", "edu.cn", "cn", "alipay.com", "tencent.com", "pinduoduo.com"
    ]

    _CLASH_PROXY_DOMAINS = [
        "google.com", "googleapis.com", "gstatic.com", "ggpht.com",
        "youtube.com", "youtu.be", "googlevideo.com", "ytimg.com",
        "twitter.com", "t.co", "facebook.com", "fb.com", "instagram.com",
        "whatsapp.com", "telegram.org", "t.me",
        "github.com", "gitlab.com", "stackoverflow.com", "reddit.com",
        "cloudflare.com", "cloudflare.net",
        "netflix.com", "hulu.com", "spotify.com", "disneyplus.com", "primevideo.com"
    ]

    @staticmethod
    def _build_clash_rules() -> List[str]:
        """构建 Clash 规则列表"""
        rules = []
        # 1. 私有地址直连
        for cidr in ConfigGenerator._CLASH_PRIVATE_CIDR:
            rules.append(f"IP-CIDR,{cidr},DIRECT,no-resolve")
        # 2. 国内域名直连
        for domain in ConfigGenerator._CLASH_DIRECT_DOMAINS:
            rules.append(f"DOMAIN-SUFFIX,{domain},DIRECT")
        # 3. 国际域名代理
        for domain in ConfigGenerator._CLASH_PROXY_DOMAINS:
            rules.append(f"DOMAIN-SUFFIX,{domain},PROXY")
        # 4. GEOIP CN 直连
        rules.append("GEOIP,CN,DIRECT")
        # 5. 兜底
        rules.append("MATCH,PROXY")
        return rules

    @staticmethod
    def _build_clash_proxy_groups(proxy_names: List[str]) -> List[Dict[str, Any]]:
        """构建 Clash 代理组"""
        return [
            {
                "name": "AUTO",
                "type": "url-test",
                "url": "http://www.gstatic.com/generate_204",
                "interval": 300,
                "proxies": proxy_names.copy()
            },
            {
                "name": "PROXY",
                "type": "select",
                "proxies": ["AUTO", "DIRECT"] + proxy_names
            }
        ]

    @staticmethod
    def _proxy_to_clash_entry(proxy: Proxy, proxy_name: str) -> Dict[str, Any]:
        """将单个 Proxy 模型转换为 Clash proxy 条目"""
        proto = proxy.protocol.lower()

        if proto in ["http", "https", "http(s)"]:
            return {
                "name": proxy_name,
                "type": "http",
                "server": proxy.ip,
                "port": proxy.port,
                "username": proxy.username or "",
                "password": proxy.password or "",
                "tls": proto == "https"
            }

        elif proto == "socks5":
            entry = {
                "name": proxy_name,
                "type": "socks5",
                "server": proxy.ip,
                "port": proxy.port,
                "udp": True
            }
            if proxy.username and proxy.password:
                entry["username"] = proxy.username
                entry["password"] = proxy.password
            if proxy.port == 443:
                entry["tls"] = True
                entry["skip-cert-verify"] = True
            return entry

        elif "trojan" in proto:
            password = proxy.password or ""
            if not password:
                password = uuid.uuid5(uuid.NAMESPACE_DNS, f"{proxy.ip}:{proxy.port}").hex
            entry = {
                "name": proxy_name,
                "type": "trojan",
                "server": proxy.ip,
                "port": proxy.port,
                "password": password,
                "tls": True,
                "skip-cert-verify": True
            }
            if proxy.sni:
                entry["sni"] = proxy.sni
            return entry

        elif "vmess" in proto:
            vmess_uuid = proxy.uuid or ""
            if not vmess_uuid:
                vmess_uuid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{proxy.ip}:{proxy.port}"))
            network = proxy.network or "tcp"
            entry = {
                "name": proxy_name,
                "type": "vmess",
                "server": proxy.ip,
                "port": proxy.port,
                "uuid": vmess_uuid,
                "alterId": 0,
                "cipher": proxy.cipher or "auto",
                "network": network
            }
            if network in ["h2", "grpc"]:
                entry["tls"] = True
            if proxy.sni:
                entry["sni"] = proxy.sni
            return entry

        elif "shadowsocks" in proto or "ss" in proto:
            return {
                "name": proxy_name,
                "type": "ss",
                "server": proxy.ip,
                "port": proxy.port,
                "cipher": proxy.cipher or "aes-256-gcm",
                "password": proxy.password or ""
            }

        # 不支持的协议 fallback 为 http
        return {
            "name": proxy_name,
            "type": "http",
            "server": proxy.ip,
            "port": proxy.port
        }

    @staticmethod
    def generate_clash_config(proxies: List[Proxy], name_prefix: str = "proxy") -> Dict[str, Any]:
        """生成完整 Clash 配置字典"""
        clash_proxies = []
        proxy_names = []
        used_names = set()

        for i, proxy in enumerate(proxies):
            base_name = proxy.name or f"{name_prefix}_{i + 1}"
            proxy_name = base_name
            counter = 1
            while proxy_name in used_names:
                proxy_name = f"{base_name}_{counter}"
                counter += 1
            used_names.add(proxy_name)

            entry = ConfigGenerator._proxy_to_clash_entry(proxy, proxy_name)
            clash_proxies.append(entry)
            proxy_names.append(proxy_name)

        config = {
            "port": 7890,
            "socks-port": 7891,
            "allow-lan": False,
            "mode": "Rule",
            "log-level": "info",
            "external-controller": ":9090",
            "proxies": clash_proxies,
            "proxy-groups": ConfigGenerator._build_clash_proxy_groups(proxy_names),
            "rules": ConfigGenerator._build_clash_rules()
        }

        # 没有可用代理时，规则退化为全部直连
        if not clash_proxies:
            config["rules"] = ["MATCH,DIRECT"]
            config["proxy-groups"] = []

        return config

    @staticmethod
    def generate_clash_yaml(proxies: List[Proxy], name_prefix: str = "proxy") -> str:
        """生成完整 Clash YAML 配置文本"""
        config = ConfigGenerator.generate_clash_config(proxies, name_prefix)
        return yaml.dump(config, allow_unicode=True, sort_keys=False)

    @staticmethod
    def generate_v2ray_config(proxies: List[Proxy], name_prefix: str = "proxy") -> Dict[str, Any]:
        v2ray_proxies = []
        used_names = set()

        for i, proxy in enumerate(proxies):
            proto = proxy.protocol.lower()
            base_name = proxy.name or f"{name_prefix}_{i+1}"
            proxy_name = base_name
            counter = 1
            while proxy_name in used_names:
                proxy_name = f"{base_name}_{counter}"
                counter += 1
            used_names.add(proxy_name)

            if proto in ["http", "https", "http(s)"]:
                v2ray_proxies.append({
                    "tag": proxy_name,
                    "protocol": "http",
                    "settings": {
                        "servers": [{
                            "address": proxy.ip,
                            "port": proxy.port,
                            "users": []
                        }]
                    },
                    "streamSettings": {
                        "network": "tcp"
                    } if proto == "http" else {
                        "network": "tcp",
                        "security": "tls",
                        "tlsSettings": {
                            "allowInsecure": True
                        }
                    }
                })
            elif proto == "socks5":
                v2ray_proxies.append({
                    "tag": proxy_name,
                    "protocol": "socks5",
                    "settings": {
                        "servers": [{
                            "address": proxy.ip,
                            "port": proxy.port,
                            "users": []
                        }]
                    }
                })
            elif "trojan" in proto:
                password = proxy.password or ""
                if not password:
                    password = uuid.uuid5(uuid.NAMESPACE_DNS, f"{proxy.ip}:{proxy.port}").hex
                stream_settings = {
                    "network": "tcp",
                    "security": "tls",
                    "tlsSettings": {
                        "allowInsecure": True
                    }
                }
                if proxy.sni:
                    stream_settings["tlsSettings"]["serverName"] = proxy.sni
                v2ray_proxies.append({
                    "tag": proxy_name,
                    "protocol": "trojan",
                    "settings": {
                        "servers": [{
                            "address": proxy.ip,
                            "port": proxy.port,
                            "password": password
                        }]
                    },
                    "streamSettings": stream_settings
                })
            elif "vmess" in proto:
                vmess_uuid = proxy.uuid or ""
                if not vmess_uuid:
                    vmess_uuid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{proxy.ip}:{proxy.port}"))
                network = proxy.network or "tcp"
                stream_settings = {"network": network}
                if network in ["h2", "grpc"]:
                    stream_settings["security"] = "tls"
                    stream_settings["tlsSettings"] = {"allowInsecure": True}
                if proxy.sni:
                    stream_settings.setdefault("tlsSettings", {})["serverName"] = proxy.sni
                v2ray_proxies.append({
                    "tag": proxy_name,
                    "protocol": "vmess",
                    "settings": {
                        "vnext": [{
                            "address": proxy.ip,
                            "port": proxy.port,
                            "users": [{
                                "id": vmess_uuid,
                                "alterId": 0,
                                "security": proxy.cipher or "auto"
                            }]
                        }]
                    },
                    "streamSettings": stream_settings
                })
            elif "shadowsocks" in proto or "ss" in proto:
                v2ray_proxies.append({
                    "tag": proxy_name,
                    "protocol": "shadowsocks",
                    "settings": {
                        "servers": [{
                            "address": proxy.ip,
                            "port": proxy.port,
                            "password": proxy.password or "",
                            "method": proxy.cipher or "aes-256-gcm"
                        }]
                    }
                })

        config = {
            "log": {
                "loglevel": "warning"
            },
            "inbounds": [
                {
                    "port": 1080,
                    "listen": "0.0.0.0",
                    "protocol": "socks5",
                    "settings": {
                        "auth": "noauth",
                        "udp": True
                    }
                }
            ],
            "outbounds": v2ray_proxies + [{
                "tag": "direct",
                "protocol": "freedom",
                "settings": {}
            }],
            "routing": {
                "domainStrategy": "IPIfNonMatch",
                "rules": [{
                    "type": "field",
                    "outboundTag": "direct",
                    "domain": ["geosite:private", "geosite:cn"],
                    "ip": ["geoip:private", "geoip:cn"]
                }]
            }
        }

        return config

    @staticmethod
    def save_clash_config(config: Dict[str, Any], filepath: str):
        with open(filepath, 'w', encoding='utf-8') as f:
            yaml.dump(config, f, allow_unicode=True, default_flow_style=False)

    @staticmethod
    def save_v2ray_config(config: Dict[str, Any], filepath: str):
        with open(filepath, 'w', encoding='utf-8') as f:
            yaml.dump(config, f, allow_unicode=True, default_flow_style=False)
