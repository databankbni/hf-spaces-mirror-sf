"""Hugging Face Inference API client + local heuristic fallback."""
from __future__ import annotations

import logging
from typing import Any

import httpx

from app.config import settings
from app.models.schemas import CatalogItem, OutfitSlots, RecommendationItem
from app.services.catalog import filter_items, get_item, load_catalog

log = logging.getLogger(__name__)

HF_INFERENCE_URL = "https://api-inference.huggingface.co/models/{model_id}"


def _color_harmony_score(item: CatalogItem, slots: OutfitSlots) -> float:
    """Lightweight original heuristic — no scraped fashion data."""
    score = 0.5
    worn_ids = [
        slots.top_id,
        slots.bottom_id,
        slots.shoes_id,
        slots.outerwear_id,
        *slots.accessories.values(),
    ]
    worn_colors: set[str] = set()
    for wid in worn_ids:
        if not wid:
            continue
        worn = get_item(wid)
        if worn:
            worn_colors.update(c.lower() for c in worn.colors)
    if not worn_colors or not item.colors:
        return score
    item_colors = {c.lower() for c in item.colors}
    if item_colors & worn_colors:
        score += 0.25
    neutrals = {"#ffffff", "#000000", "#1a1a2e", "#2d3748", "#4a5568", "#e2e8f0"}
    if item_colors & neutrals or worn_colors & neutrals:
        score += 0.15
    return min(score, 1.0)


def _slot_gap_bonus(item: CatalogItem, slots: OutfitSlots) -> float:
    clothing_map = {
        "top": slots.top_id,
        "bottom": slots.bottom_id,
        "shoes": slots.shoes_id,
        "outerwear": slots.outerwear_id,
        "fullOutfit": slots.full_outfit_id,
    }
    if item.type.value == "clothing" and not clothing_map.get(item.category):
        return 0.35
    if item.type.value == "accessory":
        current = slots.accessories.get(item.category)
        if not current:
            return 0.2
    return 0.0


def heuristic_recommendations(
    slots: OutfitSlots,
    limit: int,
) -> list[RecommendationItem]:
    candidates = load_catalog()
    scored: list[RecommendationItem] = []
    for item in candidates:
        harmony = _color_harmony_score(item, slots)
        gap = _slot_gap_bonus(item, slots)
        score = min(harmony + gap, 1.0)
        reason_parts = []
        if gap > 0:
            reason_parts.append(f"fills empty {item.category} slot")
        if harmony > 0.6:
            reason_parts.append("color harmony")
        if not reason_parts:
            reason_parts.append("style match")
        scored.append(
            RecommendationItem(
                item=item,
                score=round(score, 3),
                reason=", ".join(reason_parts),
            )
        )
    scored.sort(key=lambda r: r.score, reverse=True)
    return scored[:limit]


async def hf_embedding_similarity(
    context: str,
    item_names: list[str],
) -> list[float] | None:
    """Optional HF feature extraction for ranking. Returns None if not configured."""
    if not settings.hf_token or not settings.hf_inference_model:
        return None

    url = HF_INFERENCE_URL.format(model_id=settings.hf_inference_model)
    headers = {"Authorization": f"Bearer {settings.hf_token}"}
    payload: dict[str, Any] = {"inputs": [context, *item_names]}

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            if not isinstance(data, list) or len(data) < 2:
                return None
            # Cosine-like dot product for demo; replace with proper sim in production
            ctx = data[0]
            if not isinstance(ctx, list):
                return None
            scores: list[float] = []
            for emb in data[1:]:
                if isinstance(emb, list) and len(emb) == len(ctx):
                    dot = sum(a * b for a, b in zip(ctx, emb))
                    scores.append(float(dot))
                else:
                    scores.append(0.0)
            return scores
    except Exception as exc:
        log.warning("HF inference failed, using heuristics: %s", exc)
        return None


async def recommend(
    slots: OutfitSlots,
    limit: int,
    context: str | None = None,
) -> tuple[list[RecommendationItem], str]:
    base = heuristic_recommendations(slots, limit * 2)
    if not context:
        return base[:limit], "heuristic"

    names = [r.item.name for r in base]
    hf_scores = await hf_embedding_similarity(context, names)
    if hf_scores is None:
        return base[:limit], "heuristic"

    merged: list[RecommendationItem] = []
    for rec, hf_s in zip(base, hf_scores):
        combined = min(rec.score * 0.6 + max(hf_s, 0) * 0.4, 1.0)
        merged.append(
            RecommendationItem(
                item=rec.item,
                score=round(combined, 3),
                reason=f"{rec.reason}; AI style context",
            )
        )
    merged.sort(key=lambda r: r.score, reverse=True)
    return merged[:limit], "hybrid"
