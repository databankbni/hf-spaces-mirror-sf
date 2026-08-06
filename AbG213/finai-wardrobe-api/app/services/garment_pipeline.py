"""Offline garment template → textured .glb/.usdz pipeline (admin)."""
from __future__ import annotations

from app.config import settings
from app.models.body_schemas import Generate3DResponse
from app.services import catalog


async def queue_generate_3d(
    item_id: str,
    template_id: str,
    texture_url: str | None,
    body_variant: str,
) -> Generate3DResponse:
    """
    Production steps:
    1. Load rigged template from template library
    2. Apply product texture / color extraction
    3. Export LOD0/1/2 glb + usdz
    4. Upload to CDN, update catalog.json license metadata
    """
    item = catalog.get_item(item_id)
    if not item:
        return Generate3DResponse(
            item_id=item_id,
            status="error",
            message="Item not found",
        )

    base = settings.cdn_base_url.rstrip("/")
    return Generate3DResponse(
        item_id=item_id,
        status="queued",
        glb_url=f"{base}/models/{item_id}_{body_variant}_lod0.glb",
        usdz_url=f"{base}/models/{item_id}_{body_variant}_lod0.usdz",
        message=(
            f"Queued template={template_id} variant={body_variant} "
            f"texture={texture_url or 'from_catalog'}"
        ),
    )
