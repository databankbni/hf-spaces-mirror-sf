from __future__ import annotations

import os
import time
from typing import Any

import httpx

from app.tools.cache import build_cache_key, get_cache, set_cache


NVD_CVE_API_URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"
NVD_CVE_PAGE_URL = "https://nvd.nist.gov/vuln/detail/{cve_id}"
HTTP_TIMEOUT_SECONDS = 8.0
MAX_ATTEMPTS = 2
RETRY_DELAY_SECONDS = 0.6


def _english_description(cve: dict[str, Any]) -> str | None:
    for item in cve.get("descriptions", []) or []:
        if item.get("lang") == "en":
            return item.get("value")
    descriptions = cve.get("descriptions", []) or []
    if descriptions:
        return descriptions[0].get("value")
    return None


def _cvss_from_metrics(metrics: dict[str, Any]) -> tuple[float | None, str | None]:
    metric_keys = ["cvssMetricV40", "cvssMetricV31", "cvssMetricV30", "cvssMetricV2"]
    for key in metric_keys:
        entries = metrics.get(key) or []
        if not entries:
            continue
        primary = entries[0]
        cvss_data = primary.get("cvssData") or {}
        score = cvss_data.get("baseScore")
        severity = primary.get("baseSeverity") or cvss_data.get("baseSeverity")
        try:
            numeric_score = float(score) if score is not None else None
        except (TypeError, ValueError):
            numeric_score = None
        return numeric_score, str(severity).lower() if severity else None
    return None, None


def _weaknesses(cve: dict[str, Any]) -> list[str]:
    values: list[str] = []
    for weakness in cve.get("weaknesses", []) or []:
        for description in weakness.get("description", []) or []:
            value = description.get("value")
            if value and value not in values:
                values.append(str(value))
    return values


def _references(cve: dict[str, Any]) -> list[str]:
    refs: list[str] = []
    references = cve.get("references") or []
    if isinstance(references, dict):
        references = references.get("referenceData", []) or []
    for item in references:
        if isinstance(item, dict):
            url = item.get("url")
            if url:
                refs.append(str(url))
    return refs


def _transform(cve_record: dict[str, Any]) -> dict[str, Any]:
    cve = cve_record.get("cve", {})
    cve_id = str(cve.get("id", "UNKNOWN"))
    cvss_score, severity = _cvss_from_metrics(cve.get("metrics", {}) or {})
    return {
        "id": cve_id,
        "title": cve_id,
        "summary": _english_description(cve),
        "severity": severity,
        "cvss_score": cvss_score,
        "weaknesses": _weaknesses(cve),
        "references": _references(cve),
        "source_url": NVD_CVE_PAGE_URL.format(cve_id=cve_id),
        "source_name": "NVD",
        "published": cve.get("published"),
        "modified": cve.get("lastModified"),
    }


def _error_result(cve_id: str, title: str, summary: str, warning: str) -> dict[str, Any]:
    return {
        "id": cve_id,
        "title": title,
        "summary": summary,
        "references": [NVD_CVE_API_URL],
        "source_url": NVD_CVE_API_URL,
        "source_name": "NVD",
        "warning": warning,
    }


def query_nvd(cve_id: str) -> dict[str, Any] | None:
    normalized_cve = cve_id.strip().upper()
    cache_key = build_cache_key("nvd", {"cve_id": normalized_cve})
    cached = get_cache(cache_key)
    if cached is not None:
        return cached

    headers: dict[str, str] = {"User-Agent": "cve-risk-advisor-agent/1.0"}
    api_key = os.getenv("NVD_API_KEY")
    if api_key:
        headers["apiKey"] = api_key

    params = {"cveId": normalized_cve}
    last_error = "Unknown error"
    for attempt in range(MAX_ATTEMPTS):
        if attempt:
            time.sleep(RETRY_DELAY_SECONDS)
        try:
            response = httpx.get(NVD_CVE_API_URL, params=params, headers=headers, timeout=HTTP_TIMEOUT_SECONDS)
            if response.status_code == 404:
                return None
            if response.status_code in {403, 429}:
                last_error = f"NVD rate limit or access response: HTTP {response.status_code}"
                continue
            response.raise_for_status()
            data = response.json()
            vulnerabilities = data.get("vulnerabilities", []) or []
            if not vulnerabilities:
                return None
            result = _transform(vulnerabilities[0])
            set_cache(cache_key, result)
            return result
        except httpx.HTTPError as exc:
            last_error = str(exc)
        except ValueError:
            return _error_result(
                normalized_cve,
                "NVD response was not valid JSON",
                "The NVD API returned a response that could not be parsed.",
                "invalid_response",
            )

    return _error_result(
        normalized_cve,
        "NVD lookup failed",
        f"NVD lookup could not be completed. {last_error}",
        "lookup_failed",
    )
