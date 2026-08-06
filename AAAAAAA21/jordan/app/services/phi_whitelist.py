"""Catalog product/program terms exempt from PHI anonymization."""

from __future__ import annotations

import re
import threading
from typing import Any

from app.services.catalog import catalog_service

_LIST_SPLIT_RE = re.compile(r"[,;]")
_PAREN_TRIM_RE = re.compile(r"^[\s()]+|[\s()]+$")
_MIN_TERM_LEN = 2
_WHITELIST_FIELDS = ("name", "id", "bundle_name", "categories", "tagline")


def _parse_listish(value: Any) -> list[str]:
    if not value:
        return []
    if isinstance(value, list):
        raw_parts = [str(v) for v in value]
    else:
        raw_parts = _LIST_SPLIT_RE.split(str(value))
    parts: list[str] = []
    for part in raw_parts:
        cleaned = _PAREN_TRIM_RE.sub("", part.strip())
        if cleaned and len(cleaned) >= _MIN_TERM_LEN:
            parts.append(cleaned)
    return parts


def _add_term(terms: set[str], value: Any) -> None:
    if value is None:
        return
    if isinstance(value, list):
        for item in value:
            _add_term(terms, item)
        return
    text = str(value).strip()
    if len(text) >= _MIN_TERM_LEN:
        terms.add(text)


def collect_catalog_whitelist_terms() -> tuple[str, ...]:
    """Return sorted catalog terms (longest first) for PHI masking."""
    terms: set[str] = set()

    for item in catalog_service._items:
        for field in _WHITELIST_FIELDS:
            _add_term(terms, item.get(field))
        for field in ("treatments", "keywords", "goals", "includes"):
            for part in _parse_listish(item.get(field)):
                _add_term(terms, part)
        for part in _parse_listish(item.get("key_treatments")):
            _add_term(terms, part)

    for entry in catalog_service._not_offered:
        _add_term(terms, entry.get("name"))

    return tuple(sorted(terms, key=len, reverse=True))


class CatalogWhitelist:
    """Lazy-loaded catalog term list used only when PHI anonymization is enabled."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._terms: tuple[str, ...] | None = None

    def get_terms(self) -> tuple[str, ...]:
        with self._lock:
            if self._terms is None:
                catalog_service._load()
                self._terms = collect_catalog_whitelist_terms()
            return self._terms

    def invalidate(self) -> None:
        with self._lock:
            self._terms = None


catalog_whitelist = CatalogWhitelist()
