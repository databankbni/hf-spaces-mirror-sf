#!/usr/bin/env python3
"""Collect a small one-week TS-Bench data sample and normalize it.

The script is intentionally conservative:
- Raw API responses are saved first and never overwritten.
- Normalized storage uses long-format CSV tables.
- Model-facing CSV/tensor inputs should be exported later by a loader from
  observations + forecast_tasks, not used as the source of truth.

Default collectors avoid API keys where possible. Some public services may be
temporarily unavailable or rate-limited; failures are captured in run_log.csv
instead of aborting the whole run.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import os
import re
import sys
import zipfile
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, date, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple
from urllib.parse import quote

import requests


UTC = timezone.utc
PARSER_VERSION = "tsbench_sample_v0.1"


RAW_SNAPSHOT_FIELDS = [
    "raw_id",
    "source_id",
    "dataset_id",
    "request_url",
    "request_params",
    "http_status",
    "fetched_at",
    "content_type",
    "content_hash",
    "raw_uri",
    "parser_version",
    "error",
]

ENTITY_FIELDS = [
    "dataset_id",
    "source_id",
    "entity_id",
    "entity_type",
    "entity_name",
    "lat",
    "lon",
    "region",
    "country",
    "timezone",
    "metadata_json",
]

VARIABLE_FIELDS = [
    "dataset_id",
    "source_id",
    "variable_id",
    "variable_name",
    "unit",
    "value_type",
    "frequency_hint",
    "aggregation",
    "is_target_default",
    "metadata_json",
]

OBSERVATION_FIELDS = [
    "dataset_id",
    "source_id",
    "entity_id",
    "variable_id",
    "timestamp",
    "available_time",
    "ingest_time",
    "value",
    "value_text",
    "value_json",
    "frequency",
    "unit",
    "quality_flag",
    "revision_id",
    "raw_id",
]

FORECAST_TASK_FIELDS = [
    "task_id",
    "dataset_id",
    "target_entity_id",
    "target_variable_id",
    "forecast_issue_time",
    "context_start",
    "context_end",
    "horizon_start",
    "horizon_end",
    "input_length",
    "horizon_length",
    "frequency",
    "covariate_variable_ids",
    "task_split",
    "created_at",
]

QUALITY_REPORT_FIELDS = [
    "dataset_id",
    "source_id",
    "entity_id",
    "variable_id",
    "window_start",
    "window_end",
    "observation_count",
    "missing_ratio",
    "duplicate_count",
    "freshness_delay_hours",
    "outlier_count",
    "api_failure_rate",
    "notes",
]

RUN_LOG_FIELDS = [
    "source_id",
    "dataset_id",
    "status",
    "started_at",
    "finished_at",
    "observation_count",
    "error",
]


def utc_now() -> datetime:
    return datetime.now(UTC)


def iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def parse_iso_datetime(value: str) -> datetime:
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def parse_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return None
        return float(value)
    text = str(value).strip()
    if not text or text.upper() in {"MM", "M", "NA", "N/A", "NULL", "NONE", "-9999", "-999.0"}:
        return None
    try:
        parsed = float(text)
    except ValueError:
        return None
    if math.isnan(parsed) or math.isinf(parsed):
        return None
    return parsed


def floor_hour(dt: datetime) -> datetime:
    return dt.astimezone(UTC).replace(minute=0, second=0, microsecond=0)


def parse_epoch_ms_or_us(value: Any) -> datetime:
    raw = int(value)
    if raw > 10_000_000_000_000:
        return datetime.fromtimestamp(raw / 1_000_000, tz=UTC)
    return datetime.fromtimestamp(raw / 1000, tz=UTC)


def safe_id(text: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_.-]+", "_", text).strip("_").lower()


def dumps(value: Any) -> str:
    if value in (None, ""):
        return ""
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=True, sort_keys=True)


def date_yyyymmdd(d: date) -> str:
    return d.strftime("%Y%m%d")


def datetime_yyyymmddhhmmss(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y%m%d%H%M%S")


def frequency_delta(freq: str) -> Optional[timedelta]:
    return {
        "1min": timedelta(minutes=1),
        "5min": timedelta(minutes=5),
        "6min": timedelta(minutes=6),
        "10min": timedelta(minutes=10),
        "15min": timedelta(minutes=15),
        "1h": timedelta(hours=1),
        "1d": timedelta(days=1),
        "snapshot": None,
    }.get(freq)


@dataclass
class Store:
    output_dir: Path
    raw_snapshots: List[Dict[str, Any]] = field(default_factory=list)
    entities: Dict[Tuple[str, str], Dict[str, Any]] = field(default_factory=dict)
    variables: Dict[Tuple[str, str], Dict[str, Any]] = field(default_factory=dict)
    observations: List[Dict[str, Any]] = field(default_factory=list)
    forecast_tasks: List[Dict[str, Any]] = field(default_factory=list)
    quality_reports: List[Dict[str, Any]] = field(default_factory=list)
    run_log: List[Dict[str, Any]] = field(default_factory=list)

    def add_entity(
        self,
        dataset_id: str,
        source_id: str,
        entity_id: str,
        entity_type: str,
        entity_name: str,
        lat: Any = "",
        lon: Any = "",
        region: str = "",
        country: str = "",
        timezone_name: str = "UTC",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        key = (dataset_id, entity_id)
        if key in self.entities:
            return
        self.entities[key] = {
            "dataset_id": dataset_id,
            "source_id": source_id,
            "entity_id": entity_id,
            "entity_type": entity_type,
            "entity_name": entity_name,
            "lat": lat,
            "lon": lon,
            "region": region,
            "country": country,
            "timezone": timezone_name,
            "metadata_json": metadata or {},
        }

    def add_variable(
        self,
        dataset_id: str,
        source_id: str,
        variable_id: str,
        variable_name: str,
        unit: str = "",
        value_type: str = "numeric",
        frequency_hint: str = "",
        aggregation: str = "",
        is_target_default: bool = False,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        key = (dataset_id, variable_id)
        if key in self.variables:
            return
        self.variables[key] = {
            "dataset_id": dataset_id,
            "source_id": source_id,
            "variable_id": variable_id,
            "variable_name": variable_name,
            "unit": unit,
            "value_type": value_type,
            "frequency_hint": frequency_hint,
            "aggregation": aggregation,
            "is_target_default": str(bool(is_target_default)).lower(),
            "metadata_json": metadata or {},
        }

    def add_observation(
        self,
        dataset_id: str,
        source_id: str,
        entity_id: str,
        variable_id: str,
        timestamp: datetime,
        available_time: datetime,
        ingest_time: datetime,
        value: Optional[float],
        frequency: str,
        unit: str = "",
        value_text: str = "",
        value_json: Any = "",
        quality_flag: Any = "",
        revision_id: str = "v1",
        raw_id: str = "",
    ) -> None:
        self.observations.append(
            {
                "dataset_id": dataset_id,
                "source_id": source_id,
                "entity_id": entity_id,
                "variable_id": variable_id,
                "timestamp": iso(timestamp),
                "available_time": iso(available_time),
                "ingest_time": iso(ingest_time),
                "value": "" if value is None else value,
                "value_text": value_text,
                "value_json": value_json,
                "frequency": frequency,
                "unit": unit,
                "quality_flag": quality_flag,
                "revision_id": revision_id,
                "raw_id": raw_id,
            }
        )


class Fetcher:
    def __init__(self, store: Store, timeout: int = 30) -> None:
        self.store = store
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": (
                    "TS-Bench data-layer prototype "
                    "(research; contact: local-run@example.invalid)"
                )
            }
        )

    def get(
        self,
        source_id: str,
        dataset_id: str,
        url: str,
        params: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        raw_ext: str = "json",
    ) -> Tuple[requests.Response, str, datetime]:
        fetched_at = utc_now()
        response: Optional[requests.Response] = None
        error = ""
        try:
            response = self.session.get(
                url,
                params=params,
                headers=headers,
                timeout=self.timeout,
            )
            content = response.content
            status = response.status_code
            content_type = response.headers.get("content-type", "")
        except Exception as exc:  # noqa: BLE001
            content = str(exc).encode("utf-8")
            status = 0
            content_type = "text/plain"
            error = str(exc)

        digest = hashlib.sha256(content).hexdigest()
        raw_id = f"{source_id}_{fetched_at.strftime('%Y%m%dT%H%M%SZ')}_{digest[:12]}"
        raw_dir = self.store.output_dir / "raw" / source_id
        raw_dir.mkdir(parents=True, exist_ok=True)
        raw_uri = raw_dir / f"{raw_id}.{raw_ext}"
        raw_uri.write_bytes(content)
        full_url = response.url if response is not None else url

        self.store.raw_snapshots.append(
            {
                "raw_id": raw_id,
                "source_id": source_id,
                "dataset_id": dataset_id,
                "request_url": full_url,
                "request_params": params or {},
                "http_status": status,
                "fetched_at": iso(fetched_at),
                "content_type": content_type,
                "content_hash": f"sha256:{digest}",
                "raw_uri": str(raw_uri),
                "parser_version": PARSER_VERSION,
                "error": error,
            }
        )

        if response is None:
            raise RuntimeError(error)
        if response.status_code >= 400:
            raise RuntimeError(f"HTTP {response.status_code}: {response.text[:300]}")
        return response, raw_id, fetched_at


def add_time_series_observations(
    store: Store,
    dataset_id: str,
    source_id: str,
    entity_id: str,
    raw_id: str,
    fetched_at: datetime,
    times: List[datetime],
    variables: Dict[str, Tuple[List[Any], str, str]],
    frequency: str,
    is_target: Optional[str] = None,
    end_dt: Optional[datetime] = None,
) -> int:
    count = 0
    for variable_id, (values, unit, variable_name) in variables.items():
        store.add_variable(
            dataset_id,
            source_id,
            variable_id,
            variable_name,
            unit=unit,
            frequency_hint=frequency,
            aggregation="instantaneous",
            is_target_default=variable_id == is_target,
        )
        for idx, ts in enumerate(times):
            if end_dt and ts > end_dt:
                continue
            if idx >= len(values):
                continue
            value = parse_float(values[idx])
            if value is None:
                continue
            store.add_observation(
                dataset_id,
                source_id,
                entity_id,
                variable_id,
                ts,
                fetched_at,
                fetched_at,
                value,
                frequency,
                unit,
                raw_id=raw_id,
            )
            count += 1
    return count


def collect_open_meteo_weather(store: Store, fetcher: Fetcher, start_dt: datetime, end_dt: datetime, args: argparse.Namespace) -> int:
    source_id = "open_meteo_weather"
    dataset_id = "open_meteo_shanghai_hourly"
    entity_id = "grid_shanghai_31.2304_121.4737"
    store.add_entity(
        dataset_id,
        source_id,
        entity_id,
        "grid",
        "Shanghai grid point",
        lat=31.2304,
        lon=121.4737,
        region="Shanghai",
        country="CN",
        timezone_name="UTC",
    )
    params = {
        "latitude": 31.2304,
        "longitude": 121.4737,
        "hourly": "temperature_2m,relative_humidity_2m,wind_speed_10m,precipitation",
        "past_days": args.days,
        "forecast_days": 1,
        "timezone": "UTC",
    }
    response, raw_id, fetched_at = fetcher.get(source_id, dataset_id, "https://api.open-meteo.com/v1/forecast", params=params)
    payload = response.json()
    hourly = payload.get("hourly", {})
    units = payload.get("hourly_units", {})
    times = [parse_iso_datetime(t) for t in hourly.get("time", [])]
    variables = {
        "temperature_2m": (hourly.get("temperature_2m", []), units.get("temperature_2m", "celsius"), "temperature_2m"),
        "relative_humidity_2m": (hourly.get("relative_humidity_2m", []), units.get("relative_humidity_2m", "%"), "relative_humidity_2m"),
        "wind_speed_10m": (hourly.get("wind_speed_10m", []), units.get("wind_speed_10m", "km/h"), "wind_speed_10m"),
        "precipitation": (hourly.get("precipitation", []), units.get("precipitation", "mm"), "precipitation"),
    }
    return add_time_series_observations(store, dataset_id, source_id, entity_id, raw_id, fetched_at, times, variables, "1h", "temperature_2m", end_dt)


def collect_open_meteo_air_quality(store: Store, fetcher: Fetcher, start_dt: datetime, end_dt: datetime, args: argparse.Namespace) -> int:
    source_id = "open_meteo_air_quality"
    dataset_id = "open_meteo_shanghai_air_quality_hourly"
    entity_id = "grid_shanghai_31.2304_121.4737"
    store.add_entity(
        dataset_id,
        source_id,
        entity_id,
        "grid",
        "Shanghai air quality grid point",
        lat=31.2304,
        lon=121.4737,
        region="Shanghai",
        country="CN",
        timezone_name="UTC",
    )
    params = {
        "latitude": 31.2304,
        "longitude": 121.4737,
        "hourly": "pm10,pm2_5,nitrogen_dioxide,carbon_monoxide",
        "past_days": args.days,
        "forecast_days": 1,
        "timezone": "UTC",
    }
    response, raw_id, fetched_at = fetcher.get(source_id, dataset_id, "https://air-quality-api.open-meteo.com/v1/air-quality", params=params)
    payload = response.json()
    hourly = payload.get("hourly", {})
    units = payload.get("hourly_units", {})
    times = [parse_iso_datetime(t) for t in hourly.get("time", [])]
    variables = {
        "pm10": (hourly.get("pm10", []), units.get("pm10", "ug/m3"), "pm10"),
        "pm2_5": (hourly.get("pm2_5", []), units.get("pm2_5", "ug/m3"), "pm2_5"),
        "nitrogen_dioxide": (hourly.get("nitrogen_dioxide", []), units.get("nitrogen_dioxide", "ug/m3"), "nitrogen_dioxide"),
        "carbon_monoxide": (hourly.get("carbon_monoxide", []), units.get("carbon_monoxide", "ug/m3"), "carbon_monoxide"),
    }
    return add_time_series_observations(store, dataset_id, source_id, entity_id, raw_id, fetched_at, times, variables, "1h", "pm2_5", end_dt)


def collect_nasa_power(store: Store, fetcher: Fetcher, start_dt: datetime, end_dt: datetime, args: argparse.Namespace) -> int:
    source_id = "nasa_power"
    dataset_id = "nasa_power_shanghai_hourly"
    entity_id = "point_shanghai_31.2304_121.4737"
    store.add_entity(
        dataset_id,
        source_id,
        entity_id,
        "grid",
        "NASA POWER Shanghai point",
        lat=31.2304,
        lon=121.4737,
        region="Shanghai",
        country="CN",
        timezone_name="UTC",
    )
    params = {
        "parameters": "T2M,RH2M,WS10M,PRECTOTCORR",
        "community": "RE",
        "longitude": 121.4737,
        "latitude": 31.2304,
        "start": date_yyyymmdd(start_dt.date()),
        "end": date_yyyymmdd(min(end_dt.date(), (utc_now() - timedelta(days=1)).date())),
        "format": "JSON",
    }
    response, raw_id, fetched_at = fetcher.get(source_id, dataset_id, "https://power.larc.nasa.gov/api/temporal/hourly/point", params=params)
    payload = response.json()
    parameter = payload.get("properties", {}).get("parameter", {})
    variable_info = {
        "T2M": ("T2M", "celsius", "temperature_2m"),
        "RH2M": ("RH2M", "%", "relative_humidity_2m"),
        "WS10M": ("WS10M", "m/s", "wind_speed_10m"),
        "PRECTOTCORR": ("PRECTOTCORR", "mm/hour", "precipitation_corrected"),
    }
    count = 0
    for param_name, (variable_id, unit, variable_name) in variable_info.items():
        series = parameter.get(param_name, {})
        store.add_variable(dataset_id, source_id, variable_id, variable_name, unit, "numeric", "1h", "instantaneous", param_name == "T2M")
        for stamp, value_raw in series.items():
            if len(str(stamp)) < 10:
                continue
            ts = datetime.strptime(str(stamp)[:10], "%Y%m%d%H").replace(tzinfo=UTC)
            if ts < start_dt or ts > end_dt:
                continue
            value = parse_float(value_raw)
            if value is None or value <= -900:
                continue
            store.add_observation(dataset_id, source_id, entity_id, variable_id, ts, fetched_at, fetched_at, value, "1h", unit, raw_id=raw_id)
            count += 1
    return count


def collect_usgs_water(store: Store, fetcher: Fetcher, start_dt: datetime, end_dt: datetime, args: argparse.Namespace) -> int:
    source_id = "usgs_water"
    dataset_id = "usgs_potomac_iv"
    site_id = "01646500"
    entity_id = f"usgs_site_{site_id}"
    params = {
        "format": "json",
        "sites": site_id,
        "period": f"P{args.days}D",
        "parameterCd": "00060,00065",
        "siteStatus": "all",
    }
    response, raw_id, fetched_at = fetcher.get(source_id, dataset_id, "https://waterservices.usgs.gov/nwis/iv/", params=params)
    payload = response.json()
    count = 0
    for series in payload.get("value", {}).get("timeSeries", []):
        source_info = series.get("sourceInfo", {})
        site_code = source_info.get("siteCode", [{}])[0].get("value", site_id)
        site_name = source_info.get("siteName", f"USGS site {site_code}")
        geo = source_info.get("geoLocation", {}).get("geogLocation", {})
        store.add_entity(
            dataset_id,
            source_id,
            f"usgs_site_{site_code}",
            "station",
            site_name,
            lat=geo.get("latitude", ""),
            lon=geo.get("longitude", ""),
            region="US",
            country="US",
            timezone_name="UTC",
            metadata={"site_code": site_code},
        )
        variable = series.get("variable", {})
        code = variable.get("variableCode", [{}])[0].get("value", "unknown")
        variable_id = f"usgs_{code}"
        unit = variable.get("unit", {}).get("unitCode", "")
        variable_name = variable.get("variableName", variable_id)
        store.add_variable(dataset_id, source_id, variable_id, variable_name, unit, "numeric", "15min", "instantaneous", code == "00060")
        for value_block in series.get("values", []):
            for point in value_block.get("value", []):
                value = parse_float(point.get("value"))
                if value is None:
                    continue
                ts = parse_iso_datetime(point["dateTime"])
                if ts < start_dt or ts > end_dt:
                    continue
                qualifiers = point.get("qualifiers", [])
                store.add_observation(
                    dataset_id,
                    source_id,
                    f"usgs_site_{site_code}",
                    variable_id,
                    ts,
                    fetched_at,
                    fetched_at,
                    value,
                    "15min",
                    unit,
                    quality_flag=qualifiers,
                    raw_id=raw_id,
                )
                count += 1
    return count


def collect_noaa_coops(store: Store, fetcher: Fetcher, start_dt: datetime, end_dt: datetime, args: argparse.Namespace) -> int:
    source_id = "noaa_coops"
    dataset_id = "noaa_coops_sf_water_level"
    station_id = "9414290"
    entity_id = f"coops_station_{station_id}"
    store.add_entity(
        dataset_id,
        source_id,
        entity_id,
        "station",
        "NOAA CO-OPS San Francisco",
        lat=37.8063,
        lon=-122.4659,
        region="CA",
        country="US",
        timezone_name="UTC",
        metadata={"station": station_id},
    )
    variable_id = "water_level"
    store.add_variable(dataset_id, source_id, variable_id, "water_level", "m", "numeric", "6min", "instantaneous", True)
    params = {
        "product": "water_level",
        "application": "TSBench",
        "begin_date": date_yyyymmdd(start_dt.date()),
        "end_date": date_yyyymmdd(end_dt.date()),
        "datum": "MLLW",
        "station": station_id,
        "time_zone": "gmt",
        "units": "metric",
        "format": "json",
    }
    response, raw_id, fetched_at = fetcher.get(source_id, dataset_id, "https://api.tidesandcurrents.noaa.gov/api/prod/datagetter", params=params)
    payload = response.json()
    if "error" in payload:
        raise RuntimeError(payload["error"].get("message", str(payload["error"])))
    count = 0
    for point in payload.get("data", []):
        value = parse_float(point.get("v"))
        if value is None:
            continue
        ts = datetime.strptime(point["t"], "%Y-%m-%d %H:%M").replace(tzinfo=UTC)
        if ts < start_dt or ts > end_dt:
            continue
        store.add_observation(
            dataset_id,
            source_id,
            entity_id,
            variable_id,
            ts,
            fetched_at,
            fetched_at,
            value,
            "6min",
            "m",
            quality_flag=point.get("q", ""),
            raw_id=raw_id,
        )
        count += 1
    return count


def collect_noaa_ndbc(store: Store, fetcher: Fetcher, start_dt: datetime, end_dt: datetime, args: argparse.Namespace) -> int:
    source_id = "noaa_ndbc"
    dataset_id = "noaa_ndbc_46013_realtime"
    station_id = "46013"
    entity_id = f"ndbc_station_{station_id}"
    store.add_entity(
        dataset_id,
        source_id,
        entity_id,
        "station",
        "NDBC station 46013",
        lat=38.235,
        lon=-123.317,
        region="CA offshore",
        country="US",
        timezone_name="UTC",
        metadata={"station": station_id},
    )
    url = f"https://www.ndbc.noaa.gov/data/realtime2/{station_id}.txt"
    response, raw_id, fetched_at = fetcher.get(source_id, dataset_id, url, raw_ext="txt")
    lines = response.text.splitlines()
    header: List[str] = []
    data_lines: List[str] = []
    for line in lines:
        if line.startswith("#YY"):
            header = line.lstrip("#").split()
        elif line and not line.startswith("#"):
            data_lines.append(line)
    if not header:
        raise RuntimeError("NDBC header not found")
    variable_defs = {
        "WSPD": ("wind_speed", "m/s"),
        "WVHT": ("wave_height", "m"),
        "PRES": ("pressure", "hPa"),
        "ATMP": ("air_temperature", "celsius"),
        "WTMP": ("water_temperature", "celsius"),
    }
    for column, (variable_id, unit) in variable_defs.items():
        store.add_variable(dataset_id, source_id, variable_id, variable_id, unit, "numeric", "10min", "instantaneous", column == "WVHT")
    count = 0
    for line in data_lines:
        values = line.split()
        if len(values) < len(header):
            continue
        row = dict(zip(header, values))
        try:
            ts = datetime(
                int(row["YY"]),
                int(row["MM"]),
                int(row["DD"]),
                int(row["hh"]),
                int(row["mm"]),
                tzinfo=UTC,
            )
        except Exception:
            continue
        if ts < start_dt or ts > end_dt:
            continue
        for column, (variable_id, unit) in variable_defs.items():
            value = parse_float(row.get(column))
            if value is None:
                continue
            store.add_observation(dataset_id, source_id, entity_id, variable_id, ts, fetched_at, fetched_at, value, "10min", unit, raw_id=raw_id)
            count += 1
    return count


def collect_gbfs_citibike(store: Store, fetcher: Fetcher, start_dt: datetime, end_dt: datetime, args: argparse.Namespace) -> int:
    source_id = "gbfs_citibike"
    dataset_id = "gbfs_citibike_current"
    info_url = "https://gbfs.citibikenyc.com/gbfs/en/station_information.json"
    status_url = "https://gbfs.citibikenyc.com/gbfs/en/station_status.json"
    info_response, info_raw_id, info_fetched = fetcher.get(source_id, dataset_id, info_url)
    status_response, status_raw_id, fetched_at = fetcher.get(source_id, dataset_id, status_url)
    info_payload = info_response.json()
    status_payload = status_response.json()
    stations = {
        str(item["station_id"]): item
        for item in info_payload.get("data", {}).get("stations", [])
    }
    statuses = status_payload.get("data", {}).get("stations", [])[: args.limit_entities]
    variables = {
        "num_bikes_available": ("bikes", True),
        "num_docks_available": ("docks", False),
    }
    for variable_id, (unit, is_target) in variables.items():
        store.add_variable(dataset_id, source_id, variable_id, variable_id, unit, "numeric", "snapshot", "instantaneous", is_target)
    count = 0
    for status in statuses:
        station_id = str(status.get("station_id", "unknown"))
        station = stations.get(station_id, {})
        entity_id = f"citibike_station_{safe_id(station_id)}"
        store.add_entity(
            dataset_id,
            source_id,
            entity_id,
            "station",
            station.get("name", f"Citi Bike station {station_id}"),
            lat=station.get("lat", ""),
            lon=station.get("lon", ""),
            region="New York City",
            country="US",
            timezone_name="America/New_York",
            metadata={"station_id": station_id, "raw_info_id": info_raw_id},
        )
        ts_raw = status.get("last_reported") or status_payload.get("last_updated")
        ts = datetime.fromtimestamp(int(ts_raw), tz=UTC) if ts_raw else fetched_at
        if ts < start_dt:
            ts = fetched_at
        for variable_id, (unit, _) in variables.items():
            value = parse_float(status.get(variable_id))
            if value is None:
                continue
            store.add_observation(dataset_id, source_id, entity_id, variable_id, ts, fetched_at, fetched_at, value, "snapshot", unit, raw_id=status_raw_id)
            count += 1
    _ = info_fetched
    return count


def collect_binance_btcusdt(store: Store, fetcher: Fetcher, start_dt: datetime, end_dt: datetime, args: argparse.Namespace) -> int:
    source_id = "binance"
    dataset_id = "binance_btcusdt_1h"
    entity_id = "crypto_btcusdt"
    store.add_entity(dataset_id, source_id, entity_id, "asset", "BTCUSDT", region="global", timezone_name="UTC")
    variable_defs = {
        "open": "USD",
        "high": "USD",
        "low": "USD",
        "close": "USD",
        "volume": "BTC",
    }
    for variable_id, unit in variable_defs.items():
        store.add_variable(dataset_id, source_id, variable_id, variable_id, unit, "numeric", "1h", "ohlcv", variable_id == "close")
    params = {
        "symbol": "BTCUSDT",
        "interval": "1h",
        "startTime": int(start_dt.timestamp() * 1000),
        "endTime": int(end_dt.timestamp() * 1000),
        "limit": 1000,
    }
    count = 0
    try:
        response, raw_id, fetched_at = fetcher.get(source_id, dataset_id, "https://api.binance.com/api/v3/klines", params=params)
        rows = response.json()
        for row in rows:
            ts = parse_epoch_ms_or_us(row[0])
            values = {
                "open": row[1],
                "high": row[2],
                "low": row[3],
                "close": row[4],
                "volume": row[5],
            }
            for variable_id, value_raw in values.items():
                value = parse_float(value_raw)
                if value is None:
                    continue
                store.add_observation(dataset_id, source_id, entity_id, variable_id, ts, fetched_at, fetched_at, value, "1h", variable_defs[variable_id], raw_id=raw_id)
                count += 1
        return count
    except Exception:
        # Fallback to official daily zip files.
        current = start_dt.date()
        while current <= end_dt.date():
            url = f"https://data.binance.vision/data/spot/daily/klines/BTCUSDT/1h/BTCUSDT-1h-{current.isoformat()}.zip"
            try:
                response, raw_id, fetched_at = fetcher.get(source_id, dataset_id, url, raw_ext="zip")
            except Exception:
                current += timedelta(days=1)
                continue
            with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
                name = archive.namelist()[0]
                text = archive.read(name).decode("utf-8")
            for row in csv.reader(io.StringIO(text)):
                if len(row) < 6:
                    continue
                try:
                    ts = parse_epoch_ms_or_us(row[0])
                except ValueError:
                    continue
                if ts < start_dt or ts > end_dt:
                    continue
                values = {
                    "open": row[1],
                    "high": row[2],
                    "low": row[3],
                    "close": row[4],
                    "volume": row[5],
                }
                for variable_id, value_raw in values.items():
                    value = parse_float(value_raw)
                    if value is None:
                        continue
                    store.add_observation(dataset_id, source_id, entity_id, variable_id, ts, fetched_at, fetched_at, value, "1h", variable_defs[variable_id], raw_id=raw_id)
                    count += 1
            current += timedelta(days=1)
        return count


def collect_coingecko_bitcoin(store: Store, fetcher: Fetcher, start_dt: datetime, end_dt: datetime, args: argparse.Namespace) -> int:
    source_id = "coingecko"
    dataset_id = "coingecko_bitcoin_7d"
    entity_id = "coin_bitcoin"
    store.add_entity(dataset_id, source_id, entity_id, "asset", "bitcoin", region="global", timezone_name="UTC")
    params = {"vs_currency": "usd", "days": args.days}
    response, raw_id, fetched_at = fetcher.get(source_id, dataset_id, "https://api.coingecko.com/api/v3/coins/bitcoin/market_chart", params=params)
    payload = response.json()
    variable_defs = {
        "price_usd": ("prices", "USD", True),
        "market_cap_usd": ("market_caps", "USD", False),
        "total_volume_usd": ("total_volumes", "USD", False),
    }
    count = 0
    for variable_id, (payload_key, unit, is_target) in variable_defs.items():
        store.add_variable(dataset_id, source_id, variable_id, variable_id, unit, "numeric", "1h", "instantaneous", is_target)
        for ts_ms, value_raw in payload.get(payload_key, []):
            ts = datetime.fromtimestamp(ts_ms / 1000, tz=UTC)
            if ts < start_dt or ts > end_dt:
                continue
            value = parse_float(value_raw)
            if value is None:
                continue
            store.add_observation(dataset_id, source_id, entity_id, variable_id, ts, fetched_at, fetched_at, value, "1h", unit, raw_id=raw_id)
            count += 1
    return count


def collect_wikimedia_pageviews(store: Store, fetcher: Fetcher, start_dt: datetime, end_dt: datetime, args: argparse.Namespace) -> int:
    source_id = "wikimedia_pageviews"
    dataset_id = "wikimedia_time_series_hourly"
    article = "Time_series"
    entity_id = f"enwiki_article_{safe_id(article)}"
    store.add_entity(dataset_id, source_id, entity_id, "page", "en.wikipedia/Time_series", region="global", timezone_name="UTC")
    variable_id = "pageviews"
    store.add_variable(dataset_id, source_id, variable_id, "pageviews", "views", "numeric", "1d", "sum", True)
    start = start_dt.strftime("%Y%m%d00")
    end = end_dt.strftime("%Y%m%d23")
    article_url = quote(article, safe="")
    url = f"https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/{article_url}/daily/{start}/{end}"
    response, raw_id, fetched_at = fetcher.get(source_id, dataset_id, url)
    payload = response.json()
    count = 0
    for item in payload.get("items", []):
        ts = datetime.strptime(item["timestamp"][:10], "%Y%m%d%H").replace(tzinfo=UTC)
        if ts < start_dt or ts > end_dt:
            continue
        value = parse_float(item.get("views"))
        if value is None:
            continue
        store.add_observation(dataset_id, source_id, entity_id, variable_id, ts, fetched_at, fetched_at, value, "1d", "views", raw_id=raw_id)
        count += 1
    return count


def collect_nws_observations(store: Store, fetcher: Fetcher, start_dt: datetime, end_dt: datetime, args: argparse.Namespace) -> int:
    source_id = "nws_observations"
    dataset_id = "nws_ksfo_observations"
    station_id = "KSFO"
    entity_id = f"nws_station_{station_id.lower()}"
    store.add_entity(
        dataset_id,
        source_id,
        entity_id,
        "station",
        "NWS KSFO observations",
        lat=37.619,
        lon=-122.365,
        region="CA",
        country="US",
        timezone_name="UTC",
        metadata={"station": station_id},
    )
    variable_defs = {
        "temperature": ("temperature", "celsius", True),
        "wind_speed": ("windSpeed", "km/h", False),
        "relative_humidity": ("relativeHumidity", "%", False),
        "barometric_pressure": ("barometricPressure", "Pa", False),
    }
    for variable_id, (_, unit, is_target) in variable_defs.items():
        store.add_variable(dataset_id, source_id, variable_id, variable_id, unit, "numeric", "1h", "instantaneous", is_target)
    params = {
        "start": iso(start_dt),
        "end": iso(end_dt),
    }
    url = f"https://api.weather.gov/stations/{station_id}/observations"
    response, raw_id, fetched_at = fetcher.get(source_id, dataset_id, url, params=params)
    payload = response.json()
    count = 0
    for feature in payload.get("features", []):
        props = feature.get("properties", {})
        timestamp = props.get("timestamp")
        if not timestamp:
            continue
        ts = parse_iso_datetime(timestamp)
        if ts < start_dt or ts > end_dt:
            continue
        for variable_id, (property_name, unit, _) in variable_defs.items():
            raw_value = props.get(property_name, {})
            if not isinstance(raw_value, dict):
                continue
            value = parse_float(raw_value.get("value"))
            if value is None:
                continue
            store.add_observation(dataset_id, source_id, entity_id, variable_id, ts, fetched_at, fetched_at, value, "1h", unit, raw_id=raw_id)
            count += 1
    return count


def collect_gdelt_timeline(store: Store, fetcher: Fetcher, start_dt: datetime, end_dt: datetime, args: argparse.Namespace) -> int:
    source_id = "gdelt"
    dataset_id = "gdelt_climate_timeline"
    entity_id = "gdelt_query_climate_change"
    store.add_entity(dataset_id, source_id, entity_id, "query", "climate change", region="global", timezone_name="UTC")
    variable_id = "document_volume"
    store.add_variable(dataset_id, source_id, variable_id, "document_volume", "relative_volume", "numeric", "15min", "mean", True)
    params = {
        "query": "climate change",
        "mode": "timelinevol",
        "format": "json",
        "startdatetime": datetime_yyyymmddhhmmss(start_dt),
        "enddatetime": datetime_yyyymmddhhmmss(end_dt),
        "timelinesmooth": 0,
    }
    try:
        response, raw_id, fetched_at = fetcher.get(source_id, dataset_id, "https://api.gdeltproject.org/api/v2/doc/doc", params=params)
    except Exception:
        response, raw_id, fetched_at = fetcher.get(source_id, dataset_id, "http://api.gdeltproject.org/api/v2/doc/doc", params=params)
    payload = response.json()
    candidates: List[Dict[str, Any]] = []
    for item in payload.get("timeline", []):
        if isinstance(item, dict) and isinstance(item.get("data"), list):
            candidates.extend(item["data"])
    if not candidates and isinstance(payload.get("data"), list):
        candidates = payload["data"]
    count = 0
    for item in candidates:
        stamp = item.get("date") or item.get("datetime")
        value_raw = item.get("value") or item.get("norm") or item.get("count")
        if not stamp:
            continue
        try:
            if "-" in str(stamp):
                ts = parse_iso_datetime(str(stamp))
            else:
                ts = datetime.strptime(str(stamp)[:14], "%Y%m%d%H%M%S").replace(tzinfo=UTC)
        except Exception:
            continue
        if ts < start_dt or ts > end_dt:
            continue
        value = parse_float(value_raw)
        if value is None:
            continue
        store.add_observation(dataset_id, source_id, entity_id, variable_id, ts, fetched_at, fetched_at, value, "15min", "relative_volume", raw_id=raw_id)
        count += 1
    return count


def collect_usgs_earthquake(store: Store, fetcher: Fetcher, start_dt: datetime, end_dt: datetime, args: argparse.Namespace) -> int:
    source_id = "usgs_earthquake"
    dataset_id = "usgs_earthquake_all_week_hourly"
    entity_id = "earth_global"
    store.add_entity(dataset_id, source_id, entity_id, "global_region", "Global earthquakes", region="global", timezone_name="UTC")
    variables = {
        "earthquake_count": ("events", True),
        "earthquake_avg_magnitude": ("magnitude", False),
        "earthquake_max_magnitude": ("magnitude", False),
    }
    for variable_id, (unit, is_target) in variables.items():
        store.add_variable(dataset_id, source_id, variable_id, variable_id, unit, "numeric", "1h", "aggregate", is_target)
    response, raw_id, fetched_at = fetcher.get(source_id, dataset_id, "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_week.geojson")
    payload = response.json()
    bucket: Dict[datetime, List[float]] = defaultdict(list)
    for feature in payload.get("features", []):
        props = feature.get("properties", {})
        ts_ms = props.get("time")
        mag = parse_float(props.get("mag"))
        if ts_ms is None or mag is None:
            continue
        ts = floor_hour(datetime.fromtimestamp(ts_ms / 1000, tz=UTC))
        if ts < start_dt or ts > end_dt:
            continue
        bucket[ts].append(mag)
    count = 0
    for ts, mags in sorted(bucket.items()):
        values = {
            "earthquake_count": float(len(mags)),
            "earthquake_avg_magnitude": sum(mags) / len(mags),
            "earthquake_max_magnitude": max(mags),
        }
        for variable_id, value in values.items():
            store.add_observation(dataset_id, source_id, entity_id, variable_id, ts, fetched_at, fetched_at, value, "1h", variables[variable_id][0], raw_id=raw_id)
            count += 1
    return count


def collect_noaa_ncei_daily(store: Store, fetcher: Fetcher, start_dt: datetime, end_dt: datetime, args: argparse.Namespace) -> int:
    source_id = "noaa_ncei"
    dataset_id = "noaa_ncei_nyc_daily_summaries"
    station_id = "USW00014732"
    entity_id = f"ncei_station_{station_id}"
    store.add_entity(
        dataset_id,
        source_id,
        entity_id,
        "station",
        "NCEI daily summaries USW00014732",
        lat=40.779,
        lon=-73.880,
        region="NY",
        country="US",
        timezone_name="UTC",
        metadata={"station": station_id},
    )
    params = {
        "dataset": "daily-summaries",
        "stations": station_id,
        "startDate": start_dt.date().isoformat(),
        "endDate": end_dt.date().isoformat(),
        "dataTypes": "TAVG,TMAX,TMIN,PRCP",
        "format": "json",
        "units": "metric",
        "includeAttributes": "false",
    }
    response, raw_id, fetched_at = fetcher.get(source_id, dataset_id, "https://www.ncei.noaa.gov/access/services/data/v1", params=params)
    rows = response.json()
    variable_defs = {
        "TAVG": ("daily_avg_temperature", "celsius", True),
        "TMAX": ("daily_max_temperature", "celsius", False),
        "TMIN": ("daily_min_temperature", "celsius", False),
        "PRCP": ("daily_precipitation", "mm", False),
    }
    for code, (variable_id, unit, is_target) in variable_defs.items():
        store.add_variable(dataset_id, source_id, variable_id, variable_id, unit, "numeric", "1d", "daily", is_target)
    count = 0
    for row in rows:
        if "DATE" not in row:
            continue
        ts = datetime.fromisoformat(row["DATE"]).replace(tzinfo=UTC)
        for code, (variable_id, unit, _) in variable_defs.items():
            value = parse_float(row.get(code))
            if value is None:
                continue
            store.add_observation(dataset_id, source_id, entity_id, variable_id, ts, fetched_at, fetched_at, value, "1d", unit, raw_id=raw_id)
            count += 1
    return count


COLLECTORS: Dict[str, Callable[[Store, Fetcher, datetime, datetime, argparse.Namespace], int]] = {
    "open_meteo_weather": collect_open_meteo_weather,
    "open_meteo_air_quality": collect_open_meteo_air_quality,
    "nasa_power": collect_nasa_power,
    "usgs_water": collect_usgs_water,
    "noaa_coops": collect_noaa_coops,
    "noaa_ndbc": collect_noaa_ndbc,
    "gbfs_citibike": collect_gbfs_citibike,
    "binance": collect_binance_btcusdt,
    "coingecko": collect_coingecko_bitcoin,
    "wikimedia_pageviews": collect_wikimedia_pageviews,
    "nws_observations": collect_nws_observations,
    "gdelt": collect_gdelt_timeline,
    "usgs_earthquake": collect_usgs_earthquake,
    "noaa_ncei": collect_noaa_ncei_daily,
}

DEFAULT_COLLECTORS = [
    "open_meteo_weather",
    "open_meteo_air_quality",
    "nasa_power",
    "usgs_water",
    "noaa_coops",
    "noaa_ndbc",
    "gbfs_citibike",
    "binance",
    "coingecko",
    "wikimedia_pageviews",
    "nws_observations",
    "usgs_earthquake",
    "noaa_ncei",
]


def generate_forecast_tasks(store: Store, created_at: datetime, max_tasks_per_dataset: int = 3) -> None:
    grouped: Dict[Tuple[str, str, str], List[Dict[str, Any]]] = defaultdict(list)
    for obs in store.observations:
        grouped[(obs["dataset_id"], obs["entity_id"], obs["variable_id"])].append(obs)

    variable_lookup = {
        (row["dataset_id"], row["variable_id"]): row
        for row in store.variables.values()
    }
    dataset_counts: Dict[str, int] = defaultdict(int)

    for (dataset_id, entity_id, variable_id), rows in sorted(grouped.items()):
        if dataset_counts[dataset_id] >= max_tasks_per_dataset:
            continue
        var = variable_lookup.get((dataset_id, variable_id), {})
        if var.get("is_target_default") != "true":
            continue
        rows_sorted = sorted(rows, key=lambda row: row["timestamp"])
        timestamps = [parse_iso_datetime(row["timestamp"]) for row in rows_sorted]
        if not timestamps:
            continue
        freq = rows_sorted[-1]["frequency"]
        delta = frequency_delta(freq) or timedelta(hours=1)
        unique_timestamps = sorted(set(timestamps))
        if freq == "1d":
            horizon_length = 2
            input_length = min(5, max(1, len(unique_timestamps) - horizon_length))
        elif freq == "snapshot":
            input_length = 1
            horizon_length = 1
        else:
            input_length = min(96, max(1, len(unique_timestamps)))
            horizon_length = 24

        if len(unique_timestamps) > horizon_length and freq != "snapshot":
            context_end = unique_timestamps[-horizon_length - 1]
            horizon_start = unique_timestamps[-horizon_length]
            horizon_end = unique_timestamps[-1]
            context_candidates = [ts for ts in unique_timestamps if ts <= context_end]
            context_start = context_candidates[max(0, len(context_candidates) - input_length)]
            input_length = len([ts for ts in context_candidates if ts >= context_start])
            horizon_length = len([ts for ts in unique_timestamps if horizon_start <= ts <= horizon_end])
        else:
            context_end = unique_timestamps[-1]
            context_start = unique_timestamps[max(0, len(unique_timestamps) - input_length)]
            horizon_start = context_end + delta
            horizon_end = horizon_start + delta * (horizon_length - 1)
        covariates = sorted(
            row["variable_id"]
            for (ds, vid), row in variable_lookup.items()
            if ds == dataset_id and vid != variable_id
        )

        task_id = safe_id(f"task_{dataset_id}_{entity_id}_{variable_id}_{context_end.strftime('%Y%m%dT%H%M%SZ')}")
        store.forecast_tasks.append(
            {
                "task_id": task_id,
                "dataset_id": dataset_id,
                "target_entity_id": entity_id,
                "target_variable_id": variable_id,
                "forecast_issue_time": iso(created_at),
                "context_start": iso(context_start),
                "context_end": iso(context_end),
                "horizon_start": iso(horizon_start),
                "horizon_end": iso(horizon_end),
                "input_length": input_length,
                "horizon_length": horizon_length,
                "frequency": freq,
                "covariate_variable_ids": covariates,
                "task_split": "sample_week",
                "created_at": iso(created_at),
            }
        )
        dataset_counts[dataset_id] += 1


def generate_quality_reports(store: Store, run_started: datetime, run_finished: datetime) -> None:
    grouped: Dict[Tuple[str, str, str, str], List[Dict[str, Any]]] = defaultdict(list)
    for obs in store.observations:
        grouped[(obs["dataset_id"], obs["source_id"], obs["entity_id"], obs["variable_id"])].append(obs)
    failures_by_dataset: Dict[str, int] = defaultdict(int)
    total_by_dataset: Dict[str, int] = defaultdict(int)
    for log in store.run_log:
        total_by_dataset[log["dataset_id"]] += 1
        if log["status"] != "ok":
            failures_by_dataset[log["dataset_id"]] += 1

    for (dataset_id, source_id, entity_id, variable_id), rows in sorted(grouped.items()):
        timestamps = [parse_iso_datetime(row["timestamp"]) for row in rows]
        timestamp_strings = [row["timestamp"] for row in rows]
        duplicate_count = len(timestamp_strings) - len(set(timestamp_strings))
        latest = max(timestamps)
        earliest = min(timestamps)
        values = [parse_float(row["value"]) for row in rows if parse_float(row["value"]) is not None]
        outlier_count = 0
        if len(values) >= 5:
            mean = sum(values) / len(values)
            variance = sum((value - mean) ** 2 for value in values) / len(values)
            std = math.sqrt(variance)
            if std > 0:
                outlier_count = sum(1 for value in values if abs(value - mean) > 5 * std)
        freq = rows[-1]["frequency"]
        delta = frequency_delta(freq)
        missing_ratio = ""
        if delta is not None and len(timestamps) > 1:
            expected = int((latest - earliest) / delta) + 1
            if expected > 0:
                missing_ratio = max(0.0, min(1.0, 1.0 - len(set(timestamp_strings)) / expected))
        api_failure_rate = ""
        if total_by_dataset.get(dataset_id):
            api_failure_rate = failures_by_dataset[dataset_id] / total_by_dataset[dataset_id]
        store.quality_reports.append(
            {
                "dataset_id": dataset_id,
                "source_id": source_id,
                "entity_id": entity_id,
                "variable_id": variable_id,
                "window_start": iso(earliest),
                "window_end": iso(latest),
                "observation_count": len(rows),
                "missing_ratio": missing_ratio,
                "duplicate_count": duplicate_count,
                "freshness_delay_hours": round((run_finished - latest).total_seconds() / 3600, 3),
                "outlier_count": outlier_count,
                "api_failure_rate": api_failure_rate,
                "notes": "",
            }
        )


def normalize_row(row: Dict[str, Any], fields: List[str]) -> Dict[str, Any]:
    normalized: Dict[str, Any] = {}
    for field_name in fields:
        value = row.get(field_name, "")
        if isinstance(value, (dict, list, tuple)):
            normalized[field_name] = dumps(value)
        else:
            normalized[field_name] = value
    return normalized


def write_csv(path: Path, fields: List[str], rows: Iterable[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow(normalize_row(row, fields))


def write_outputs(store: Store) -> None:
    normalized_dir = store.output_dir / "normalized"
    write_csv(normalized_dir / "raw_snapshots.csv", RAW_SNAPSHOT_FIELDS, store.raw_snapshots)
    write_csv(normalized_dir / "entities.csv", ENTITY_FIELDS, store.entities.values())
    write_csv(normalized_dir / "variables.csv", VARIABLE_FIELDS, store.variables.values())
    write_csv(normalized_dir / "observations.csv", OBSERVATION_FIELDS, store.observations)
    write_csv(normalized_dir / "forecast_tasks.csv", FORECAST_TASK_FIELDS, store.forecast_tasks)
    write_csv(normalized_dir / "quality_reports.csv", QUALITY_REPORT_FIELDS, store.quality_reports)
    write_csv(normalized_dir / "run_log.csv", RUN_LOG_FIELDS, store.run_log)

    summary = {
        "generated_at": iso(utc_now()),
        "output_dir": str(store.output_dir),
        "raw_snapshots": len(store.raw_snapshots),
        "entities": len(store.entities),
        "variables": len(store.variables),
        "observations": len(store.observations),
        "forecast_tasks": len(store.forecast_tasks),
        "quality_reports": len(store.quality_reports),
        "run_log": store.run_log,
        "notes": [
            "CSV files are normalized storage artifacts for this minimal prototype.",
            "For production, keep the same schema but prefer Parquet, DuckDB, or PostgreSQL.",
            "Model-specific wide CSV files should be exported from observations + forecast_tasks.",
        ],
    }
    (store.output_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")


def parse_args(argv: List[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Collect and normalize a one-week TS-Bench data sample.")
    parser.add_argument("--days", type=int, default=7, help="Number of trailing days to collect.")
    parser.add_argument("--output", default="data/sample_week", help="Output directory.")
    parser.add_argument("--timeout", type=int, default=30, help="HTTP timeout in seconds.")
    parser.add_argument("--limit-entities", type=int, default=25, help="Entity cap for high-cardinality snapshot sources such as GBFS.")
    parser.add_argument("--max-tasks-per-dataset", type=int, default=3, help="Maximum forecast tasks generated per dataset.")
    parser.add_argument("--only", nargs="*", choices=sorted(COLLECTORS.keys()), help="Run only selected collectors.")
    parser.add_argument("--list", action="store_true", help="List collectors and exit.")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero if any collector fails.")
    return parser.parse_args(argv)


def main(argv: List[str]) -> int:
    args = parse_args(argv)
    if args.list:
        for name in sorted(COLLECTORS):
            print(name)
        return 0

    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)
    store = Store(output_dir=output_dir)
    fetcher = Fetcher(store=store, timeout=args.timeout)
    run_started = utc_now()
    end_dt = run_started
    start_dt = end_dt - timedelta(days=args.days)

    selected = args.only or DEFAULT_COLLECTORS
    any_failed = False
    for name in selected:
        collector = COLLECTORS[name]
        started_at = utc_now()
        before = len(store.observations)
        dataset_id = ""
        try:
            added = collector(store, fetcher, start_dt, end_dt, args)
            status = "ok"
            error = ""
            after = len(store.observations)
            observation_count = after - before if added is None else added
            matching = [row for row in store.observations[before:after]]
            dataset_id = matching[0]["dataset_id"] if matching else name
        except Exception as exc:  # noqa: BLE001
            any_failed = True
            status = "failed"
            error = str(exc)
            observation_count = 0
            dataset_id = name
        finished_at = utc_now()
        store.run_log.append(
            {
                "source_id": name,
                "dataset_id": dataset_id,
                "status": status,
                "started_at": iso(started_at),
                "finished_at": iso(finished_at),
                "observation_count": observation_count,
                "error": error,
            }
        )
        print(f"{name:24s} {status:7s} observations={observation_count} {error[:100]}")

    run_finished = utc_now()
    generate_forecast_tasks(store, created_at=run_finished, max_tasks_per_dataset=args.max_tasks_per_dataset)
    generate_quality_reports(store, run_started, run_finished)
    write_outputs(store)
    print()
    print(f"Output: {output_dir}")
    print(f"Raw snapshots: {len(store.raw_snapshots)}")
    print(f"Entities: {len(store.entities)}")
    print(f"Variables: {len(store.variables)}")
    print(f"Observations: {len(store.observations)}")
    print(f"Forecast tasks: {len(store.forecast_tasks)}")
    print(f"Quality reports: {len(store.quality_reports)}")
    return 1 if (args.strict and any_failed) else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
