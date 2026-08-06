from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.config import DATA_DIR
from app.services.catalog import catalog_service

MAPPINGS_FILE = DATA_DIR / "mappings" / "symptom_to_program.json"
NORMALIZATION_FILE = DATA_DIR / "mappings" / "query_normalization.json"


class SymptomRouter:
    def __init__(self) -> None:
        self._mappings: list[dict[str, Any]] = []
        self._replacements: list[dict[str, str]] = []
        self._load()

    def _load(self) -> None:
        if MAPPINGS_FILE.exists():
            data = json.loads(MAPPINGS_FILE.read_text(encoding="utf-8"))
            self._mappings = data.get("mappings", [])
        if NORMALIZATION_FILE.exists():
            norm_data = json.loads(NORMALIZATION_FILE.read_text(encoding="utf-8"))
            self._replacements = norm_data.get("replacements", [])

    def _normalize_query(self, message: str) -> str:
        text = message.lower()
        for entry in self._replacements:
            source = entry.get("from", "")
            target = entry.get("to", "")
            if source and target:
                text = text.replace(source, target)
        return text

    def match(self, message: str, limit: int = 3) -> dict[str, Any]:
        text = self._normalize_query(message)
        best_score = 0
        best_match: dict[str, Any] | None = None
        matched_keywords: list[str] = []

        for mapping in self._mappings:
            score = 0
            hits: list[str] = []
            for symptom in mapping.get("symptoms", []):
                s = symptom.lower()
                if s in text:
                    score += len(s.split()) + 2
                    hits.append(symptom)

            if score > best_score:
                best_score = score
                best_match = mapping
                matched_keywords = hits

        if not best_match or best_score == 0:
            return {"primary": None, "secondary": [], "bundle": None, "not_offered": None, "keywords": []}

        primary_id = best_match.get("primary_program_id")
        secondary_ids = best_match.get("secondary_program_ids", [])
        bundle_id = best_match.get("bundle_id")
        not_offered = best_match.get("not_offered")

        primary = catalog_service.get_by_id(primary_id) if primary_id else None
        secondary = [
            catalog_service.get_by_id(sid)
            for sid in secondary_ids[:limit]
            if catalog_service.get_by_id(sid)
        ]
        bundle = catalog_service.get_by_id(bundle_id) if bundle_id else None

        return {
            "primary": catalog_service.to_summary(primary) if primary else None,
            "secondary": [catalog_service.to_summary(s) for s in secondary if s],
            "bundle": catalog_service.to_summary(bundle) if bundle else None,
            "not_offered": not_offered,
            "keywords": matched_keywords,
        }


symptom_router = SymptomRouter()
