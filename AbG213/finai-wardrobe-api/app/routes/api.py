"""API route handlers."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, File, Header, HTTPException, Query, UploadFile

from app.models.schemas import (
    AvatarProfile,
    CatalogItem,
    CustomItemUploadResponse,
    Outfit,
    OutfitCreate,
    RecommendationRequest,
    RecommendationResponse,
    WardrobeSyncRequest,
    WardrobeSyncResponse,
)
from app.services import catalog, recommendations, wardrobe

router = APIRouter()


def _user_id(x_user_id: str | None) -> str:
    return x_user_id or "anonymous"


@router.get("/avatars", response_model=list[AvatarProfile])
async def list_avatars() -> list[AvatarProfile]:
    return catalog.load_avatars()


@router.get("/avatars/{avatar_id}", response_model=AvatarProfile)
async def get_avatar(avatar_id: str) -> AvatarProfile:
    match = next((a for a in catalog.load_avatars() if a.id == avatar_id), None)
    if not match:
        raise HTTPException(status_code=404, detail="Avatar not found")
    return match


@router.get("/items", response_model=list[CatalogItem])
async def list_items(
    category: str | None = None,
    type: str | None = Query(None, alias="type"),
    color: str | None = None,
    brand: str | None = None,
    gender: str | None = None,
    q: str | None = None,
) -> list[CatalogItem]:
    return catalog.filter_items(
        category=category,
        item_type=type,
        color=color,
        brand=brand,
        gender=gender,
        query=q,
    )


@router.get("/items/{item_id}", response_model=CatalogItem)
async def get_item(item_id: str) -> CatalogItem:
    item = catalog.get_item(item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    return item


@router.get("/outfits", response_model=list[Outfit])
async def list_outfits(x_user_id: str | None = Header(None)) -> list[Outfit]:
    return await wardrobe.list_outfits(_user_id(x_user_id))


@router.post("/outfits", response_model=Outfit, status_code=201)
async def create_outfit(
    body: OutfitCreate,
    x_user_id: str | None = Header(None),
) -> Outfit:
    return await wardrobe.create_outfit(_user_id(x_user_id), body)


@router.post("/recommendations", response_model=RecommendationResponse)
async def get_recommendations(body: RecommendationRequest) -> RecommendationResponse:
    items, source = await recommendations.recommend(
        body.current_slots,
        body.limit,
        body.context,
    )
    return RecommendationResponse(items=items, source=source)


@router.post("/sync-user-wardrobe", response_model=WardrobeSyncResponse)
async def sync_user_wardrobe(body: WardrobeSyncRequest) -> WardrobeSyncResponse:
    outfits, favorites, recents, server_ts = await wardrobe.sync_wardrobe(body)
    return WardrobeSyncResponse(
        outfits=outfits,
        favorites=favorites,
        recents=recents,
        server_updated_at=server_ts,
    )


@router.post("/upload-custom-item", response_model=CustomItemUploadResponse)
async def upload_custom_item(
    file: UploadFile = File(...),
    category: str = Query(...),
    name: str = Query("Custom item"),
    x_user_id: str | None = Header(None),
) -> CustomItemUploadResponse:
    """
    Asset pipeline stub: validate → queue optimize → CDN (production).
    Accepts glTF/GLB or WebP thumbnail for MVP testing on HF.
    """
    allowed = {
        "model/gltf-binary",
        "model/gltf+json",
        "image/webp",
        "image/png",
        "image/jpeg",
    }
    content_type = file.content_type or ""
    if content_type not in allowed and not (file.filename or "").endswith(".glb"):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported type: {content_type}. Use glb or webp.",
        )

    item_id = f"custom_{uuid.uuid4().hex[:10]}"
    # Production: S3 → validate → Draco/meshopt → CDN
    return CustomItemUploadResponse(
        item_id=item_id,
        status="queued",
        message=(
            f"Item '{name}' ({category}) queued for validation. "
            f"User={_user_id(x_user_id)}. Pipeline: optimize → CDN."
        ),
    )
