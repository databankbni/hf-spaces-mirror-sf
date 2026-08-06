# -*- coding: utf-8 -*-
"""
GeoIP Service - 代理归属地（Country 属性）解析服务

两级解析策略：
1. 本地 GeoLite2 mmdb 文件存在时优先（免费、离线、无限速）
2. 否则回退 ip-api.com 批量接口（100 IP/请求，免费档 15 请求/分钟，
   尊重 X-Rl/X-Ttl 限速响应头，429 时按 Ttl 退避重试）

解析结果写回 proxies 表（country 存 ISO 两字母码，与界面筛选口径一致），
私有/保留地址写入哨兵值 GEOIP_UNKNOWN_MARK，避免每次任务反复查询。
"""
import asyncio
from typing import Dict, List, Optional, Tuple

import httpx

from config import (
    GEODB_PATH, GEOIP_BATCH_API_URL, GEOIP_BATCH_SIZE,
    GEOIP_ENRICH_LIMIT, GEOIP_UNKNOWN_MARK
)

try:
    from core.geoip import get_geoip
except ImportError:
    # geoip2 未安装时降级为仅在线解析（requirements.txt 已声明 geoip2，正常部署不受影响）
    get_geoip = None


class GeoIPService:
    """代理归属地解析服务"""

    def __init__(self, proxy_repository):
        self.repository = proxy_repository

    # ---------- 单 IP 解析（mmdb 优先） ----------

    def _lookup_mmdb(self, ip: str) -> Optional[Tuple[str, str, str]]:
        """本地 mmdb 查询（mmap 微秒级），返回 (country, region, city)；无库或未命中返回 None"""
        if get_geoip is None:
            return None
        info = get_geoip(GEODB_PATH).lookup(ip)
        if info.get("country_code"):
            return info["country_code"], info.get("region", ""), info.get("city", "")
        return None

    # ---------- 在线批量解析（ip-api.com） ----------

    async def _post_batch_with_retry(
        self, client: httpx.AsyncClient, chunk: List[str], max_retries: int = 3
    ) -> list:
        """POST 一批 IP，限速退避重试；返回接口 JSON 数组（失败返回空）"""
        url = f"{GEOIP_BATCH_API_URL}?fields=status,message,countryCode,regionName,city,query"
        for attempt in range(max_retries):
            try:
                resp = await client.post(url, json=chunk)
            except Exception as e:
                if attempt == max_retries - 1:
                    print(f"GeoIP 批量解析请求失败: {type(e).__name__}: {e}")
                    return []
                await asyncio.sleep(2 * (attempt + 1))
                continue

            if resp.status_code == 200:
                # 限速头：本分钟剩余次数耗尽时睡到重置（X-Rl 剩余，X-Ttl 重置秒数）
                remaining = resp.headers.get("X-Rl", "")
                ttl = resp.headers.get("X-Ttl", "")
                if remaining.isdigit() and int(remaining) <= 0 and ttl.isdigit():
                    await asyncio.sleep(min(int(ttl), 65))
                try:
                    return resp.json()
                except Exception:
                    return []

            if resp.status_code == 429:
                ttl = resp.headers.get("X-Ttl", "")
                await asyncio.sleep(min(int(ttl) if ttl.isdigit() else 60, 65))
                continue

            if attempt < max_retries - 1:
                await asyncio.sleep(2 * (attempt + 1))
        return []

    async def _lookup_batch_online(self, ips: List[str]) -> Dict[str, Tuple[str, str, str]]:
        """ip-api.com 批量解析，返回 {ip: (country, region, city)}"""
        results: Dict[str, Tuple[str, str, str]] = {}
        async with httpx.AsyncClient(timeout=15) as client:
            for i in range(0, len(ips), GEOIP_BATCH_SIZE):
                chunk = ips[i:i + GEOIP_BATCH_SIZE]
                data = await self._post_batch_with_retry(client, chunk)
                for item in data:
                    ip = item.get("query", "")
                    if not ip:
                        continue
                    if item.get("status") == "success":
                        results[ip] = (
                            item.get("countryCode") or GEOIP_UNKNOWN_MARK,
                            item.get("regionName", ""),
                            item.get("city", "")
                        )
                    else:
                        # private/reserved/invalid 均永久不可解析，写哨兵避免反复查询
                        results[ip] = (GEOIP_UNKNOWN_MARK, "", item.get("message", ""))
        return results

    # ---------- 对外入口 ----------

    async def resolve_ips(self, ips: List[str]) -> Dict[str, Tuple[str, str, str]]:
        """解析一组 IP 的归属地：mmdb 优先，未命中的走在线批量接口"""
        results: Dict[str, Tuple[str, str, str]] = {}
        remaining: List[str] = []
        for ip in ips:
            hit = self._lookup_mmdb(ip)
            if hit:
                results[ip] = hit
            else:
                remaining.append(ip)
        if remaining:
            results.update(await self._lookup_batch_online(remaining))
        return results

    async def enrich_missing_proxies(self, limit: int = GEOIP_ENRICH_LIMIT) -> dict:
        """
        回填 country 为空的代理归属地。
        SQL 层按 IP 去重，同一 IP 的多条代理记录（不同端口）一次 UPDATE 全覆盖。
        """
        ips = await self.repository.get_unresolved_geo_ips(limit)
        if not ips:
            return {"resolved": 0, "updated": 0, "total_ips": 0}

        resolved = await self.resolve_ips(ips)
        entries = [(country, region, city, ip) for ip, (country, region, city) in resolved.items()]
        updated = await self.repository.update_geo_by_ip(entries)
        return {"resolved": len(entries), "updated": updated, "total_ips": len(ips)}
