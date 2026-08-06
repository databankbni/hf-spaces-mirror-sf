"""Try-on preview — garment composite (demo) or FinAI Diffusion when trained."""
from __future__ import annotations

import base64
import io
import logging
import statistics
from dataclasses import dataclass
from pathlib import Path

import httpx
from fastapi import HTTPException
from PIL import Image, ImageDraw, ImageFilter

from app.config import settings
from app.services import catalog

log = logging.getLogger(__name__)

IMAGE_SIZE = 256
THUMBS_DIR = Path(__file__).resolve().parent.parent / "data" / "thumbs"


@dataclass(frozen=True)
class TorsoRegion:
    x: float
    y: float
    width: float
    height: float


def _decode_image(image_base64: str) -> Image.Image:
    raw = image_base64.strip()
    if "," in raw:
        raw = raw.split(",", 1)[1]
    try:
        data = base64.b64decode(raw)
        img = Image.open(io.BytesIO(data)).convert("RGB")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid image_base64: {exc}") from exc
    return img


def _encode_jpeg(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def _resize_rgb(img: Image.Image, size: int = IMAGE_SIZE) -> Image.Image:
    return img.resize((size, size), Image.Resampling.LANCZOS)


def _make_mask_and_masked(person: Image.Image, torso: TorsoRegion) -> tuple[Image.Image, Image.Image]:
    w, h = person.size
    x0 = int(max(0.0, min(1.0, torso.x)) * w)
    y0 = int(max(0.0, min(1.0, torso.y)) * h)
    x1 = int(max(0.0, min(1.0, torso.x + torso.width)) * w)
    y1 = int(max(0.0, min(1.0, torso.y + torso.height)) * h)
    x0, x1 = min(x0, x1), max(x0, x1)
    y0, y1 = min(y0, y1), max(y0, y1)
    if x1 - x0 < 8 or y1 - y0 < 8:
        raise HTTPException(status_code=400, detail="Torso region too small for try-on mask.")

    pad_x = int((x1 - x0) * 0.08)
    pad_y = int((y1 - y0) * 0.10)
    x0 = max(0, x0 - pad_x)
    y0 = max(0, y0 - pad_y)
    x1 = min(w, x1 + pad_x)
    y1 = min(h, y1 + pad_y)

    mask = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(mask)
    radius = max(10, int(min(x1 - x0, y1 - y0) * 0.10))
    draw.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=255)

    masked = person.copy()
    gray = Image.new("RGB", (w, h), (128, 128, 128))
    masked.paste(gray, mask=mask)
    return mask, masked


def _encode_png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


async def _load_garment_bytes(item_id: str) -> bytes:
    item = catalog.get_item(item_id)
    if not item:
        raise HTTPException(status_code=404, detail=f"Catalog item not found: {item_id}")

    for ext in (".jpg", ".jpeg", ".png", ".webp"):
        local = THUMBS_DIR / f"{item_id}{ext}"
        if local.exists():
            return local.read_bytes()

    thumb = item.thumbnail_url
    if not thumb.startswith("http"):
        raise HTTPException(status_code=404, detail=f"Garment thumbnail missing locally: {item_id}")

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            resp = await client.get(thumb)
            resp.raise_for_status()
            return resp.content
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail=f"Could not fetch garment image: {exc}") from exc


def _expand_torso(torso: TorsoRegion) -> TorsoRegion:
    pad_x = torso.width * 0.10
    pad_y = torso.height * 0.12
    x = max(0.0, torso.x - pad_x)
    y = max(0.0, torso.y - pad_y)
    width = min(1.0 - x, torso.width + pad_x * 2)
    height = min(1.0 - y, torso.height + pad_y * 2)
    return TorsoRegion(x=x, y=y, width=width, height=height)


def _cutout_garment(img: Image.Image, threshold: int = 232) -> Image.Image:
    rgba = img.convert("RGBA")
    pixels = rgba.load()
    w, h = rgba.size
    min_x, min_y, max_x, max_y = w, h, 0, 0
    for y in range(h):
        for x in range(w):
            r, g, b, a = pixels[x, y]
            lum = (int(r) + int(g) + int(b)) // 3
            sat = max(r, g, b) - min(r, g, b)
            transparent = min(r, g, b) >= threshold or (lum >= threshold - 10 and sat < 28)
            if transparent:
                pixels[x, y] = (0, 0, 0, 0)
            elif lum >= threshold - 24:
                fade = (lum - (threshold - 24)) / 24.0
                alpha = int(255 * (1.0 - fade))
                pixels[x, y] = (r, g, b, alpha)
            if pixels[x, y][3] > 20:
                min_x = min(min_x, x)
                min_y = min(min_y, y)
                max_x = max(max_x, x)
                max_y = max(max_y, y)

    if max_x <= min_x or max_y <= min_y:
        return rgba

    pad = 2
    min_x = max(0, min_x - pad)
    min_y = max(0, min_y - pad)
    max_x = min(w - 1, max_x + pad)
    max_y = min(h - 1, max_y + pad)
    cropped = rgba.crop((min_x, min_y, max_x + 1, max_y + 1))
    alpha = cropped.split()[3].filter(ImageFilter.GaussianBlur(1))
    cropped.putalpha(alpha)
    return cropped


def _feather_mask(mask: Image.Image, radius: int = 14) -> Image.Image:
    return mask.filter(ImageFilter.GaussianBlur(radius))


def _composite_garment(person: Image.Image, garment: Image.Image, mask: Image.Image) -> Image.Image:
    """Place catalog garment cutout on the person torso (demo / untrained fallback)."""
    bbox = mask.getbbox()
    if not bbox:
        return person
    x0, y0, x1, y1 = bbox
    tw, th = x1 - x0, y1 - y0

    fitted = garment.copy()
    fitted.thumbnail((tw, th), Image.Resampling.LANCZOS)
    gw, gh = fitted.size
    if gw == 0 or gh == 0:
        return person

    scale = max(tw / gw, th / gh)
    fitted = fitted.resize((max(1, int(gw * scale)), max(1, int(gh * scale))), Image.Resampling.LANCZOS)
    gw, gh = fitted.size
    paste_x = x0 + (tw - gw) // 2
    paste_y = y0 + max(0, int(th * 0.04))

    layer = Image.new("RGBA", person.size, (0, 0, 0, 0))
    layer.paste(fitted, (paste_x, paste_y), fitted)

    result = person.convert("RGBA")
    result.paste(layer, (0, 0), _feather_mask(mask))
    return result.convert("RGB")


def _composite_diffusion(person: Image.Image, tryon: Image.Image, mask: Image.Image) -> Image.Image:
    """Blend diffusion output into the original photo using the torso mask."""
    tryon = tryon.convert("RGB").resize(person.size, Image.Resampling.LANCZOS)
    result = person.convert("RGBA")
    layer = tryon.convert("RGBA")
    result.paste(layer, (0, 0), _feather_mask(mask))
    return result.convert("RGB")


def _looks_noisy(img: Image.Image) -> bool:
    """Untrained smoke checkpoints produce static — detect and fall back."""
    gray = img.convert("L").resize((128, 128), Image.Resampling.BILINEAR)
    pixels = list(gray.getdata())
    if len(pixels) < 2:
        return True
    return statistics.pstdev(pixels) > 52


def _tryon_service_url() -> str:
    for candidate in (settings.tryon_service_url, settings.hf_tryon_space_url):
        url = (candidate or "").strip()
        if url:
            return url.rstrip("/")
    return ""


async def generate_tryon(
    *,
    person_image_base64: str,
    top_item_id: str,
    torso: TorsoRegion,
    guidance_scale: float = 7.5,
    num_inference_steps: int = 50,
    seed: int | None = None,
) -> tuple[bytes, str, str]:
    """Return JPEG bytes, source label, and user-facing message."""
    person = _decode_image(person_image_base64)
    torso = _expand_torso(torso)
    mask, masked = _make_mask_and_masked(person, torso)

    garment_raw = await _load_garment_bytes(top_item_id)
    garment_cutout = _cutout_garment(Image.open(io.BytesIO(garment_raw)).convert("RGB"))

    if settings.tryon_preview_only:
        preview = _composite_garment(person, garment_cutout, mask)
        return (
            _encode_jpeg(preview),
            "preview",
            "Styled preview — train the diffusion model for photorealistic AI try-on.",
        )

    service = _tryon_service_url()
    if not service:
        preview = _composite_garment(person, garment_cutout, mask)
        return (
            _encode_jpeg(preview),
            "preview",
            "Diffusion server not configured — showing styled garment preview.",
        )

    masked_s = _resize_rgb(masked)
    mask_s = _resize_rgb(mask.convert("RGB")).convert("L")
    garment = _resize_rgb(garment_cutout.convert("RGB"))

    files = {
        "garment": ("garment.jpg", _encode_jpeg(garment), "image/jpeg"),
        "masked": ("masked.jpg", _encode_jpeg(masked_s), "image/jpeg"),
        "mask": ("mask.png", _encode_png(mask_s), "image/png"),
    }
    data: dict[str, str | float | int] = {
        "guidance_scale": guidance_scale,
        "num_inference_steps": num_inference_steps,
    }
    if seed is not None:
        data["seed"] = seed

    endpoint = f"{service}/v1/tryon"
    log.info("Calling diffusion try-on at %s for item %s", endpoint, top_item_id)

    try:
        async with httpx.AsyncClient(timeout=180.0) as client:
            resp = await client.post(endpoint, files=files, data=data)
            if resp.status_code >= 400:
                detail = resp.text[:500]
                raise HTTPException(
                    status_code=502,
                    detail=f"Diffusion try-on failed ({resp.status_code}): {detail}",
                )
            tryon_img = Image.open(io.BytesIO(resp.content)).convert("RGB")
            if _looks_noisy(tryon_img):
                log.warning("Diffusion output looks untrained/noisy — using garment preview fallback")
                preview = _composite_garment(person, garment_cutout, mask)
                return (
                    _encode_jpeg(preview),
                    "preview",
                    "Model not trained yet — showing styled preview instead of noise.",
                )
            merged = _composite_diffusion(person, tryon_img, mask)
            return _encode_jpeg(merged), "diffusion", "AI try-on generated successfully."
    except httpx.TimeoutException as exc:
        raise HTTPException(status_code=504, detail="AI try-on timed out — try fewer steps.") from exc
    except HTTPException:
        raise
    except httpx.HTTPError as exc:
        preview = _composite_garment(person, garment_cutout, mask)
        return (
            _encode_jpeg(preview),
            "preview",
            f"Diffusion unavailable ({exc}) — showing styled preview.",
        )
