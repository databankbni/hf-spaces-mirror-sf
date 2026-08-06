"""FinAI Wardrobe API — mobile backend (Phase 1). Test on HF before iOS/Android."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.models.schemas import HealthResponse
from app.routes.api import router
from app.routes.body_aware import router as body_router
from app.services import catalog, wardrobe

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    await wardrobe.init_db()
    log.info("Wardrobe DB ready at %s", settings.database_path)
    log.info(
        "HF inference: %s",
        "configured" if settings.hf_token and settings.hf_inference_model else "heuristic-only",
    )
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.api_version,
    description=(
        "Mobile-first wardrobe API — catalog, outfits, AI recommendations, sync. "
        "Deploy to Hugging Face Docker Space for integration testing before native apps."
    ),
    lifespan=lifespan,
)

origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins if origins != ["*"] else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(body_router, prefix="/api/v1")
app.include_router(router, prefix="/api/v1")

_thumbs_dir = Path(__file__).resolve().parent / "data" / "thumbs"
_thumbs_dir.mkdir(parents=True, exist_ok=True)
app.mount("/static/thumbs", StaticFiles(directory=str(_thumbs_dir)), name="thumbs")


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        version=settings.api_version,
        hf_configured=bool(settings.hf_token and settings.hf_inference_model),
        catalog_items=len(catalog.load_catalog()),
        body_aware=True,
    )


@app.get("/")
async def root() -> dict[str, str]:
    return {
        "service": settings.app_name,
        "docs": "/docs",
        "health": "/health",
        "api": "/api/v1",
    }
