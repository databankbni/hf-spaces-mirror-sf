"""Server-side body shape fallback — primary path is on-device Vision (iOS)."""
from __future__ import annotations

from app.models.body_schemas import AvatarFromPhotoResponse, BlendShapeParams


async def estimate_from_photo(
    image_base64: str | None,
    image_url: str | None,
) -> AvatarFromPhotoResponse:
    """
    Production: run lightweight pose model or delegate to Vision-compatible service.
    MVP: return neutral blend shapes for avatar library mapping.
    """
    _ = image_base64, image_url
    return AvatarFromPhotoResponse(
        avatar_id="avatar_alpha",
        blend_shapes=BlendShapeParams(
            height_ratio=0.52,
            shoulder_width=0.48,
            hip_width=0.50,
            torso_length=0.51,
            body_type_hint="athletic",
        ),
        confidence=0.65,
        source="server_stub",
    )
