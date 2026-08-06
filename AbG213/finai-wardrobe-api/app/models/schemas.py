"""API request/response models — mobile + backend contract."""
from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class ClothingCategory(str, Enum):
    TOP = "top"
    BOTTOM = "bottom"
    SHOES = "shoes"
    OUTERWEAR = "outerwear"
    FULL_OUTFIT = "fullOutfit"


class AccessoryCategory(str, Enum):
    CHAIN = "chain"
    CAP = "cap"
    HAT = "hat"
    EARRINGS = "earrings"
    GLASSES = "glasses"
    SUNGLASSES = "sunglasses"
    WATCH = "watch"
    BRACELET = "bracelet"
    RING = "ring"
    BACKPACK = "backpack"
    BELT = "belt"


class ItemType(str, Enum):
    CLOTHING = "clothing"
    ACCESSORY = "accessory"


class CatalogItem(BaseModel):
    id: str
    name: str
    type: ItemType
    category: str
    brand: str = "FinAI Originals"
    colors: list[str] = Field(default_factory=list)
    material: str = "cotton"
    sizes: list[str] = Field(default_factory=lambda: ["S", "M", "L", "XL"])
    gender: str = "unisex"
    thumbnail_url: str
    preview_url: str = ""
    model_url: str = ""
    model_lod_urls: dict[str, str] = Field(default_factory=dict)
    attach_bone: str | None = None
    layer: int = 0
    available: bool = True
    license: str = "FinAI-Original-1.0"
    price_cents: int | None = None


class AvatarProfile(BaseModel):
    id: str
    name: str
    body_type: str
    skin_tone: str
    gender_neutral: bool = True
    model_url: str
    model_lod_urls: dict[str, str] = Field(default_factory=dict)
    thumbnail_url: str
    polycount: int
    license: str = "FinAI-Original-1.0"


class OutfitSlots(BaseModel):
    top_id: str | None = None
    bottom_id: str | None = None
    shoes_id: str | None = None
    outerwear_id: str | None = None
    full_outfit_id: str | None = None
    accessories: dict[str, str | None] = Field(default_factory=dict)


class Outfit(BaseModel):
    id: str
    user_id: str
    avatar_id: str
    name: str = "My outfit"
    slots: OutfitSlots
    updated_at: str


class OutfitCreate(BaseModel):
    avatar_id: str
    name: str = "My outfit"
    slots: OutfitSlots


class RecommendationRequest(BaseModel):
    avatar_id: str
    current_slots: OutfitSlots
    limit: int = Field(default=8, ge=1, le=50)
    context: str | None = None


class RecommendationItem(BaseModel):
    item: CatalogItem
    score: float
    reason: str


class RecommendationResponse(BaseModel):
    items: list[RecommendationItem]
    source: str  # "hf_inference" | "heuristic" | "hybrid"


class WardrobeSyncRequest(BaseModel):
    user_id: str
    outfits: list[Outfit]
    favorites: list[str] = Field(default_factory=list)
    recents: list[str] = Field(default_factory=list)
    client_updated_at: str


class WardrobeSyncResponse(BaseModel):
    outfits: list[Outfit]
    favorites: list[str]
    recents: list[str]
    server_updated_at: str


class CustomItemUploadResponse(BaseModel):
    item_id: str
    status: str
    message: str


class HealthResponse(BaseModel):
    status: str
    version: str
    hf_configured: bool
    catalog_items: int
    body_aware: bool = True
