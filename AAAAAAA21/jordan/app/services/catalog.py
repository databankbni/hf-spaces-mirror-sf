from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from app.config import DATA_DIR

CATALOG_DIR = DATA_DIR / "catalog"
_PRICE_RE = re.compile(r"\$?\s*(\d+(?:\.\d+)?)")


class CatalogService:
    def __init__(self) -> None:
        self._items: list[dict[str, Any]] = []
        self._by_id: dict[str, dict[str, Any]] = {}
        self._not_offered: list[dict[str, str]] = []
        self._load()

    def _load(self) -> None:
        files = [
            "programs.json",
            "bundles.json",
            "iv_therapy.json",
            "im_therapy.json",
            "test_kits.json",
            "bookings.json",
        ]
        for fname in files:
            path = CATALOG_DIR / fname
            if path.exists():
                self._items.extend(json.loads(path.read_text(encoding="utf-8")))

        not_offered_path = CATALOG_DIR / "not_offered.json"
        if not_offered_path.exists():
            self._not_offered = json.loads(not_offered_path.read_text(encoding="utf-8"))

        self._by_id = {item["id"]: item for item in self._items}

    def get_by_id(self, item_id: str) -> dict[str, Any] | None:
        return self._by_id.get(item_id)

    def list_by_type(self, item_type: str) -> list[dict[str, Any]]:
        return [i for i in self._items if i.get("type") == item_type]

    def search(self, query: str, limit: int = 8) -> list[dict[str, Any]]:
        q = query.lower().strip()
        if not q:
            return []

        scored: list[tuple[int, dict[str, Any]]] = []
        for item in self._items:
            score = 0
            name = item.get("name", "").lower()
            if q in name:
                score += 10
            if name in q:
                score += 8

            for field in ("description", "tagline", "categories"):
                val = item.get(field, "")
                if val and q in str(val).lower():
                    score += 4

            for kw in item.get("keywords", []):
                if q in kw.lower() or kw.lower() in q:
                    score += 3

            for treatment in item.get("treatments", []):
                if q in treatment.lower():
                    score += 3

            for goal in item.get("goals", []):
                if q in goal.lower() or goal.lower() in q:
                    score += 2

            if score > 0:
                scored.append((score, item))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [item for _, item in scored[:limit]]

    def get_not_offered(self, query: str) -> dict[str, str] | None:
        q = query.lower()
        for entry in self._not_offered:
            if entry["name"].lower() in q or q in entry["name"].lower():
                return entry
        return None

    def to_summary(self, item: dict[str, Any]) -> dict[str, Any]:
        summary = {
            "id": item.get("id"),
            "type": item.get("type"),
            "name": item.get("name"),
            "status": item.get("status"),
            "price_from": item.get("price_from"),
            "url": item.get("url"),
            "eligibility_url": item.get("eligibility_url"),
            "description": item.get("description"),
            "tagline": item.get("tagline"),
        }
        # Only present on shop items; tells the model whether price_from is a
        # real figure it may quote or a "priced at consultation" placeholder.
        if "price_status" in item:
            summary["price_status"] = item["price_status"]
        if "orderable" in item:
            summary["orderable"] = item["orderable"]
        return summary

    @staticmethod
    def _parse_price(price_from: str | None) -> float | None:
        if not price_from:
            return None
        match = _PRICE_RE.search(str(price_from))
        if not match:
            return None
        return float(match.group(1))

    def list_programs(self, limit: int = 20) -> list[dict[str, Any]]:
        programs = [
            i for i in self._items
            if i.get("type") == "program" and i.get("status", "active") == "active"
        ]
        programs.sort(key=lambda p: p.get("name", ""))
        return [self.to_summary(p) for p in programs[:limit]]

    def get_program_treatments(self, program_id: str) -> list[str]:
        item = self.get_by_id(program_id)
        if not item:
            return []
        return list(item.get("treatments") or [])

    def get_cheapest_programs(self, limit: int = 3) -> list[dict[str, Any]]:
        priced: list[tuple[float, dict[str, Any]]] = []
        for item in self._items:
            if item.get("type") != "program":
                continue
            price = self._parse_price(item.get("price_from"))
            if price is None:
                continue
            priced.append((price, item))
        priced.sort(key=lambda x: x[0])
        seen: set[str] = set()
        results: list[dict[str, Any]] = []
        for _, item in priced:
            item_id = item.get("id", "")
            if item_id in seen:
                continue
            seen.add(item_id)
            results.append(self.to_summary(item))
            if len(results) >= limit:
                break
        return results


catalog_service = CatalogService()
