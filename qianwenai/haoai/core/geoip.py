# -*- coding: utf-8 -*-
"""
GeoIP Module for proxy location identification
"""
import geoip2.database
import geoip2.models
from typing import Optional
from pathlib import Path

from core.models import Proxy


class GeoIP:
    def __init__(self, db_path: str = "GeoLite2-Country.mmdb"):
        self.db_path = db_path
        self._reader: Optional[geoip2.database.Reader] = None

    def _get_reader(self) -> Optional[geoip2.database.Reader]:
        if self._reader is None:
            if Path(self.db_path).exists():
                try:
                    self._reader = geoip2.database.Reader(self.db_path)
                except Exception:
                    pass
        return self._reader

    def lookup(self, ip: str) -> dict:
        reader = self._get_reader()
        if not reader:
            return {
                "country": "",
                "country_code": "",
                "city": "",
                "region": "",
                "latitude": 0.0,
                "longitude": 0.0
            }

        try:
            response = reader.city(ip)
            return {
                "country": response.country.name or "",
                "country_code": response.country.iso_code or "",
                "city": response.city.name or "",
                "region": response.subdivisions.most_specific.name if response.subdivisions else "",
                "latitude": response.location.latitude or 0.0,
                "longitude": response.location.longitude or 0.0
            }
        except Exception:
            return {
                "country": "",
                "country_code": "",
                "city": "",
                "region": "",
                "latitude": 0.0,
                "longitude": 0.0
            }

    def enrich_proxy(self, proxy: Proxy) -> Proxy:
        if not proxy.region and proxy.ip:
            info = self.lookup(proxy.ip)
            proxy.country = info.get("country", "")
            proxy.region = info.get("region", "")
            proxy.city = info.get("city", "")
        return proxy

    def close(self):
        if self._reader:
            self._reader.close()
            self._reader = None


_geoip_instance: Optional[GeoIP] = None


def get_geoip(db_path: str = "GeoLite2-Country.mmdb") -> GeoIP:
    global _geoip_instance
    if _geoip_instance is None:
        _geoip_instance = GeoIP(db_path)
    return _geoip_instance
