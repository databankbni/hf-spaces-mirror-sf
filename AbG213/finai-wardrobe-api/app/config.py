"""Runtime configuration (env vars)."""
from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "FinAI Wardrobe API"
    api_version: str = "1.0.0"
    database_path: str = "./data/wardrobe.db"
    catalog_path: str = "./app/data/catalog.json"
    avatars_path: str = "./app/data/avatars.json"

    # Hugging Face Inference API (recommendations / optional try-on router)
    hf_token: str = ""
    hf_inference_model: str = ""  # e.g. sentence-transformers/all-MiniLM-L6-v2
    hf_clip_model: str = ""  # e.g. openai/clip-vit-base-patch32 (embeddings only)
    hf_tryon_space_url: str = ""  # legacy alias
    tryon_service_url: str = ""  # FinAI Diffusion serve.py base, e.g. http://127.0.0.1:8000
    tryon_preview_only: bool = True  # styled garment composite until model is trained

    # Redis (optional — recommendations/catalog hot cache)
    redis_url: str = ""

    # CDN base for 3D assets (mobile clients stream from here)
    cdn_base_url: str = "https://cdn.example.com/finai-assets"

    # Auth stub (JWT in production)
    require_auth: bool = False
    jwt_secret: str = "dev-only-change-in-production"

    cors_origins: str = "*"


settings = Settings()
