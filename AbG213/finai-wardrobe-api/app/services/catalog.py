"""Synthetic catalog loader — original assets only."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from app.config import settings
from app.models.schemas import AvatarProfile, CatalogItem


@lru_cache(maxsize=1)
def load_catalog() -> list[CatalogItem]:
    path = Path(settings.catalog_path)
    if not path.is_file():
        return []
    payload = json.loads(path.read_text())
    return [CatalogItem.model_validate(row) for row in payload.get("items", [])]


@lru_cache(maxsize=1)
def load_avatars() -> list[AvatarProfile]:
    path = Path(settings.avatars_path)
    if not path.is_file():
        return []
    payload = json.loads(path.read_text())
    return [AvatarProfile.model_validate(row) for row in payload.get("avatars", [])]


def get_item(item_id: str) -> CatalogItem | None:
    return next((i for i in load_catalog() if i.id == item_id), None)


def filter_items(
    *,
    category: str | None = None,
    item_type: str | None = None,
    color: str | None = None,
    brand: str | None = None,
    gender: str | None = None,
    query: str | None = None,
) -> list[CatalogItem]:
    items = load_catalog()
    if category:
        items = [i for i in items if i.category == category]
    if item_type:
        items = [i for i in items if i.type.value == item_type]
    if brand:
        items = [i for i in items if brand.lower() in i.brand.lower()]
    if gender:
        items = [i for i in items if i.gender in (gender, "unisex")]
    if color:
        color_l = color.lower()
        items = [i for i in items if any(color_l in c.lower() for c in i.colors)]
    if query:
        q = query.lower()
        items = [
            i
            for i in items
            if q in i.name.lower() or q in i.category.lower() or q in i.brand.lower()
        ]
    return [i for i in items if i.available]
