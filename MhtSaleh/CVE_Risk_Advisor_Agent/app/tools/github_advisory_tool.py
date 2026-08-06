from __future__ import annotations

import time
from typing import Any

import httpx

from app.tools.cache import build_cache_key, get_cache, set_cache
from app.tools.osv_tool import normalize_ecosystem


GITHUB_ADVISORIES_URL = "https://api.github.com/advisories"
HTTP_TIMEOUT_SECONDS = 8.0
MAX_ATTEMPTS = 2
RETRY_DELAY_SECONDS = 0.4
GITHUB_ECOSYSTEMS = {
    "PyPI": "pip",
    "npm": "npm",
    "Maven": "maven",
    "Go": "go",
    "crates.io": "rust",
    "NuGet": "nuget",
    "RubyGems": "rubygems",
}


def _transform(item: dict[str, Any]) -> dict[str, Any]:
    identifiers = item.get("identifiers") or []
    aliases = [identifier.get("value") for identifier in identifiers if identifier.get("value")]
    return {
        "id": item.get("ghsa_id") or item.get("cve_id") or "GHSA_UNKNOWN",
        "title": item.get("summary") or item.get("ghsa_id"),
        "summary": item.get("description") or item.get("summary"),
        "severity": item.get("severity"),
        "cvss_score": (item.get("cvss") or {}).get("score"),
        "aliases": aliases,
        "affected_ranges": [],
        "fixed_versions": [],
        "references": [item.get("html_url")] if item.get("html_url") else [],
        "source_url": item.get("html_url"),
        "source_name": "GitHub Advisory Database",
        "published": item.get("published_at"),
        "modified": item.get("updated_at"),
    }


def _warning(warning_id: str, title: str, summary: str, warning: str) -> list[dict[str, Any]]:
    return [
        {
            "id": warning_id,
            "title": title,
            "summary": summary,
            "source_url": GITHUB_ADVISORIES_URL,
            "source_name": "GitHub Advisory Database",
            "references": [GITHUB_ADVISORIES_URL],
            "warning": warning,
        }
    ]


def query_github_advisories(package_name: str, ecosystem: str) -> list[dict[str, Any]]:
    normalized_ecosystem = normalize_ecosystem(ecosystem)
    github_ecosystem = GITHUB_ECOSYSTEMS.get(normalized_ecosystem)
    if not github_ecosystem:
        return _warning(
            "GITHUB_UNSUPPORTED_ECOSYSTEM",
            "GitHub advisory lookup skipped",
            f"GitHub advisory API does not support ecosystem '{normalized_ecosystem}' for this tool.",
            "unsupported_ecosystem",
        )

    params = {"affects": package_name, "ecosystem": github_ecosystem, "per_page": 20}
    cache_key = build_cache_key("github_advisories", params)
    cached = get_cache(cache_key)
    if cached is not None:
        return cached

    headers = {"Accept": "application/vnd.github+json", "User-Agent": "cve-risk-advisor-agent/1.0"}
    last_error = "Unknown error"
    for attempt in range(MAX_ATTEMPTS):
        if attempt:
            time.sleep(RETRY_DELAY_SECONDS)
        try:
            response = httpx.get(GITHUB_ADVISORIES_URL, params=params, headers=headers, timeout=HTTP_TIMEOUT_SECONDS)
            if response.status_code in {403, 429}:
                return _warning(
                    "GITHUB_RATE_LIMITED",
                    "GitHub advisory lookup rate-limited",
                    "GitHub returned a rate-limit response, so this optional lookup was skipped.",
                    "rate_limited",
                )
            response.raise_for_status()
            data = response.json()
            findings = [_transform(item) for item in data if isinstance(item, dict)]
            set_cache(cache_key, findings)
            return findings
        except httpx.HTTPError as exc:
            last_error = str(exc)
        except ValueError:
            return _warning(
                "GITHUB_RESPONSE_ERROR",
                "GitHub advisory response was not valid JSON",
                "The GitHub advisory API returned a response that could not be parsed.",
                "invalid_response",
            )

    return _warning(
        "GITHUB_LOOKUP_ERROR",
        "GitHub advisory lookup failed",
        f"GitHub advisory lookup could not be completed: {last_error}",
        "lookup_failed",
    )
