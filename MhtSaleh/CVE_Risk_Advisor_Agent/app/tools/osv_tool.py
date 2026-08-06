from __future__ import annotations

import time
from typing import Any

import httpx

from app.tools.cache import build_cache_key, get_cache, set_cache


OSV_QUERY_URL = "https://api.osv.dev/v1/query"
OSV_VULN_URL = "https://osv.dev/vulnerability/{vuln_id}"
HTTP_TIMEOUT_SECONDS = 8.0
MAX_ATTEMPTS = 2
RETRY_DELAY_SECONDS = 0.4
ECOSYSTEM_ALIASES = {
    "pypi": "PyPI",
    "python": "PyPI",
    "pip": "PyPI",
    "npm": "npm",
    "node": "npm",
    "javascript": "npm",
    "maven": "Maven",
    "java": "Maven",
    "go": "Go",
    "golang": "Go",
    "crates.io": "crates.io",
    "crate": "crates.io",
    "rust": "crates.io",
    "nuget": "NuGet",
    ".net": "NuGet",
    "dotnet": "NuGet",
    "rubygems": "RubyGems",
    "ruby": "RubyGems",
}


def normalize_ecosystem(ecosystem: str) -> str:
    value = ecosystem.strip()
    return ECOSYSTEM_ALIASES.get(value.lower(), value)


def _severity_from_osv(vuln: dict[str, Any]) -> tuple[str | None, float | None]:
    severities = vuln.get("severity") or []
    best_score: float | None = None
    best_label: str | None = None

    for item in severities:
        score_text = str(item.get("score", ""))
        score = _score_from_vector_or_number(score_text)
        if score is not None and (best_score is None or score > best_score):
            best_score = score
            best_label = _label_from_score(score)

    database_specific = vuln.get("database_specific") or {}
    severity = database_specific.get("severity")
    if severity and not best_label:
        best_label = str(severity).lower()

    return best_label, best_score


def _score_from_vector_or_number(value: str) -> float | None:
    try:
        score = float(value)
        if 0 <= score <= 10:
            return score
    except ValueError:
        return None
    return None


def _label_from_score(score: float) -> str:
    if score >= 9.0:
        return "critical"
    if score >= 7.0:
        return "high"
    if score >= 4.0:
        return "medium"
    if score > 0:
        return "low"
    return "none"


def _fixed_versions(vuln: dict[str, Any]) -> list[str]:
    fixed: set[str] = set()
    for affected in vuln.get("affected", []) or []:
        for range_item in affected.get("ranges", []) or []:
            for event in range_item.get("events", []) or []:
                fixed_value = event.get("fixed")
                if fixed_value:
                    fixed.add(str(fixed_value))
    return sorted(fixed)


def _references(vuln: dict[str, Any]) -> list[str]:
    refs: list[str] = []
    for ref in vuln.get("references", []) or []:
        url = ref.get("url")
        if url:
            refs.append(str(url))
    return refs


def _transform_vuln(vuln: dict[str, Any]) -> dict[str, Any]:
    vuln_id = str(vuln.get("id", "UNKNOWN"))
    severity, cvss_score = _severity_from_osv(vuln)
    return {
        "id": vuln_id,
        "title": vuln.get("summary") or vuln_id,
        "summary": vuln.get("details") or vuln.get("summary"),
        "aliases": vuln.get("aliases") or [],
        "severity": severity,
        "cvss_score": cvss_score,
        "affected_ranges": [
            item.get("ranges", []) for item in vuln.get("affected", []) or [] if item.get("ranges")
        ],
        "fixed_versions": _fixed_versions(vuln),
        "references": _references(vuln),
        "source_url": OSV_VULN_URL.format(vuln_id=vuln_id),
        "source_name": "OSV",
        "published": vuln.get("published"),
        "modified": vuln.get("modified"),
    }


def _error_finding(error_id: str, title: str, summary: str, warning: str) -> list[dict[str, Any]]:
    return [
        {
            "id": error_id,
            "title": title,
            "summary": summary,
            "severity": None,
            "cvss_score": None,
            "references": [OSV_QUERY_URL],
            "source_url": OSV_QUERY_URL,
            "source_name": "OSV",
            "warning": warning,
        }
    ]


def query_osv(package_name: str, version: str, ecosystem: str) -> list[dict[str, Any]]:
    normalized_ecosystem = normalize_ecosystem(ecosystem)
    params = {"package_name": package_name, "version": version, "ecosystem": normalized_ecosystem}
    cache_key = build_cache_key("osv", params)
    cached = get_cache(cache_key)
    if cached is not None:
        return cached

    payload = {
        "version": version,
        "package": {"name": package_name, "ecosystem": normalized_ecosystem},
    }

    last_error = "Unknown error"
    for attempt in range(MAX_ATTEMPTS):
        if attempt:
            time.sleep(RETRY_DELAY_SECONDS)
        try:
            response = httpx.post(OSV_QUERY_URL, json=payload, timeout=HTTP_TIMEOUT_SECONDS)
            response.raise_for_status()
            data = response.json()
            findings = [_transform_vuln(vuln) for vuln in data.get("vulns", []) or []]
            set_cache(cache_key, findings)
            return findings
        except httpx.HTTPError as exc:
            last_error = str(exc)
        except ValueError:
            return _error_finding(
                "OSV_RESPONSE_ERROR",
                "OSV response was not valid JSON",
                "The OSV API returned a response that could not be parsed.",
                "invalid_response",
            )

    return _error_finding(
        "OSV_LOOKUP_ERROR",
        "OSV lookup failed",
        f"OSV lookup could not be completed: {last_error}",
        "lookup_failed",
    )
