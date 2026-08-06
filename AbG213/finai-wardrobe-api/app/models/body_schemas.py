"""Body-aware avatar + garment fitting schemas."""
from __future__ import annotations

from pydantic import BaseModel, Field


class BlendShapeParams(BaseModel):
    """Normalized 0–1 weights mapped to pre-rigged avatar blend shapes."""

    height_ratio: float = Field(0.5, ge=0.0, le=1.0)
    shoulder_width: float = Field(0.5, ge=0.0, le=1.0)
    hip_width: float = Field(0.5, ge=0.0, le=1.0)
    torso_length: float = Field(0.5, ge=0.0, le=1.0)
    body_type_hint: str = "athletic"  # maps to avatar library entry


class AvatarFromPhotoRequest(BaseModel):
    """Server fallback when on-device Vision is unavailable."""

    image_base64: str | None = None
    image_url: str | None = None


class AvatarFromPhotoResponse(BaseModel):
    avatar_id: str
    blend_shapes: BlendShapeParams
    confidence: float = Field(ge=0.0, le=1.0)
    source: str = "server_stub"  # server_stub | vision_ios


class GarmentAttachment(BaseModel):
    item_id: str
    category: str
    usdz_url: str
    glb_url: str = ""
    attach_bone: str
    layer: int = 0
    lod: str = "lod1"


class FittedOutfitResponse(BaseModel):
    avatar_id: str
    outfit_id: str | None = None
    avatar_usdz_url: str
    blend_shapes: BlendShapeParams
    garments: list[GarmentAttachment]
    license: str = "FinAI-Original-1.0"


class Generate3DRequest(BaseModel):
    template_id: str
    texture_url: str | None = None
    body_variant: str = "unisex_m"


class Generate3DResponse(BaseModel):
    item_id: str
    status: str  # queued | processing | complete
    glb_url: str = ""
    usdz_url: str = ""
    message: str = ""


class AuthTokenRequest(BaseModel):
    user_id: str
    password: str = ""  # stub — replace with OAuth


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = 3600


class TorsoRegion(BaseModel):
    """Normalized 0–1 torso box on the person photo (UIKit coordinates)."""

    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    width: float = Field(gt=0.0, le=1.0)
    height: float = Field(gt=0.0, le=1.0)


class TryOnGenerateRequest(BaseModel):
    person_image_base64: str
    top_item_id: str
    torso: TorsoRegion
    guidance_scale: float = Field(7.5, ge=1.0, le=20.0)
    num_inference_steps: int = Field(50, ge=10, le=100)
    seed: int | None = None


class TryOnGenerateResponse(BaseModel):
    image_base64: str
    source: str = "diffusion"
    message: str = "AI try-on generated successfully."
