"""CLIP embedding helpers — frozen HF model, no training."""
from __future__ import annotations

import logging
from typing import Any

import httpx

from app.config import settings

log = logging.getLogger(__name__)

HF_URL = "https://api-inference.huggingface.co/models/{model_id}"


async def clip_embed(texts: list[str]) -> list[list[float]] | None:
    """
    Run pretrained CLIP via HF Inference API.
    Default model: openai/clip-vit-base-patch32 (verify license for production).
    """
    model = settings.hf_clip_model or "openai/clip-vit-base-patch32"
    if not settings.hf_token:
        return None

    url = HF_URL.format(model_id=model)
    headers = {"Authorization": f"Bearer {settings.hf_token}"}
    payload: dict[str, Any] = {"inputs": texts}

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            if isinstance(data, list):
                return data
            return None
    except Exception as exc:
        log.warning("CLIP embed failed: %s", exc)
        return None
