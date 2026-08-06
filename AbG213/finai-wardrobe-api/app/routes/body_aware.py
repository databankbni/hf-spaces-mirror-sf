"""Body-aware + auth endpoints (additive — Phase 2)."""
from __future__ import annotations

import time
import uuid

import base64

from fastapi import APIRouter, Header, HTTPException, Query

from app.core.cache import cache_get, cache_set
from app.models.body_schemas import (
    AuthTokenRequest,
    AuthTokenResponse,
    AvatarFromPhotoRequest,
    AvatarFromPhotoResponse,
    BlendShapeParams,
    FittedOutfitResponse,
    GarmentAttachment,
    Generate3DRequest,
    Generate3DResponse,
    TryOnGenerateRequest,
    TryOnGenerateResponse,
)
from app.models.schemas import Outfit
from app.services import body_shape, catalog, garment_pipeline, tryon, wardrobe

router = APIRouter(tags=["body-aware"])


@router.post("/avatars/from-photo", response_model=AvatarFromPhotoResponse)
async def avatar_from_photo(body: AvatarFromPhotoRequest) -> AvatarFromPhotoResponse:
    """Fallback body-shape estimation. iOS should prefer on-device Vision."""
    cache_key = f"body:photo:{hash(body.image_url or body.image_base64 or '')}"
    cached = await cache_get(cache_key)
    if cached:
        return AvatarFromPhotoResponse.model_validate(cached)
    result = await body_shape.estimate_from_photo(body.image_base64, body.image_url)
    await cache_set(cache_key, result.model_dump(), ttl_seconds=600)
    return result


@router.get("/avatars/{avatar_id}/fitted-outfit", response_model=FittedOutfitResponse)
async def get_fitted_outfit(
    avatar_id: str,
    outfit_id: str | None = Query(None),
    x_user_id: str | None = Header(None),
) -> FittedOutfitResponse:
    """
    Returns CDN garment refs + blend shapes for client-side RealityKit composition.
    """
    avatar = next((a for a in catalog.load_avatars() if a.id == avatar_id), None)
    if not avatar:
        raise HTTPException(status_code=404, detail="Avatar not found")

    user_id = x_user_id or "anonymous"
    outfits = await wardrobe.list_outfits(user_id)
    outfit = None
    if outfit_id:
        outfit = next((o for o in outfits if o.id == outfit_id), None)
    elif outfits:
        outfit = outfits[0]

    slots = outfit.slots if outfit else None
    garments: list[GarmentAttachment] = []
    if slots:
        slot_map = [
            ("top", slots.top_id),
            ("bottom", slots.bottom_id),
            ("shoes", slots.shoes_id),
            ("outerwear", slots.outerwear_id),
        ]
        for category, item_id in slot_map:
            if not item_id:
                continue
            item = catalog.get_item(item_id)
            if not item:
                continue
            usdz = item.model_lod_urls.get("lod1") or item.model_url.replace(".glb", ".usdz")
            garments.append(
                GarmentAttachment(
                    item_id=item.id,
                    category=category,
                    usdz_url=usdz,
                    glb_url=item.model_url,
                    attach_bone=item.attach_bone or f"spine_{category}",
                    layer=item.layer,
                    lod="lod1",
                )
            )
        for acc_cat, acc_id in slots.accessories.items():
            if not acc_id:
                continue
            item = catalog.get_item(acc_id)
            if item:
                garments.append(
                    GarmentAttachment(
                        item_id=item.id,
                        category=acc_cat,
                        usdz_url=item.model_url.replace(".glb", ".usdz"),
                        glb_url=item.model_url,
                        attach_bone=item.attach_bone or "head",
                        layer=item.layer,
                        lod="lod1",
                    )
                )

    usdz_avatar = avatar.model_lod_urls.get("lod1", avatar.model_url).replace(".glb", ".usdz")
    return FittedOutfitResponse(
        avatar_id=avatar_id,
        outfit_id=outfit.id if outfit else None,
        avatar_usdz_url=usdz_avatar,
        blend_shapes=BlendShapeParams(body_type_hint=avatar.body_type),
        garments=garments,
        license=avatar.license,
    )


@router.get("/outfits/{outfit_id}", response_model=Outfit)
async def get_outfit(
    outfit_id: str,
    x_user_id: str | None = Header(None),
) -> Outfit:
    user_id = x_user_id or "anonymous"
    match = next((o for o in await wardrobe.list_outfits(user_id) if o.id == outfit_id), None)
    if not match:
        raise HTTPException(status_code=404, detail="Outfit not found")
    return match


@router.post("/items/{item_id}/generate-3d", response_model=Generate3DResponse)
async def generate_item_3d(item_id: str, body: Generate3DRequest) -> Generate3DResponse:
    """Admin/offline: map product → template + texture → CDN assets."""
    return await garment_pipeline.queue_generate_3d(
        item_id,
        body.template_id,
        body.texture_url,
        body.body_variant,
    )


@router.post("/auth/token", response_model=AuthTokenResponse)
async def auth_token(body: AuthTokenRequest) -> AuthTokenResponse:
    """JWT stub — replace with OAuth2 / Sign in with Apple in production."""
    _ = body.password
    token = f"stub_{uuid.uuid4().hex}"
    return AuthTokenResponse(access_token=token, expires_in=3600)


@router.post("/tryon/generate", response_model=TryOnGenerateResponse)
async def generate_tryon_preview(body: TryOnGenerateRequest) -> TryOnGenerateResponse:
    """
    AI virtual try-on via FinAI Diffusion model.

    Mobile sends person photo + torso region + catalog top id.
    Server builds mask/masked images and proxies to serve.py `/v1/tryon`.
    """
    png_bytes, source, message = await tryon.generate_tryon(
        person_image_base64=body.person_image_base64,
        top_item_id=body.top_item_id,
        torso=tryon.TorsoRegion(
            x=body.torso.x,
            y=body.torso.y,
            width=body.torso.width,
            height=body.torso.height,
        ),
        guidance_scale=body.guidance_scale,
        num_inference_steps=body.num_inference_steps,
        seed=body.seed,
    )
    encoded = base64.b64encode(png_bytes).decode("ascii")
    return TryOnGenerateResponse(
        image_base64=encoded,
        source=source,
        message=message,
    )
