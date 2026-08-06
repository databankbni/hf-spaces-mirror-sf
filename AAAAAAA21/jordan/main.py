from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.logging_config import setup_logging
from app.routes.chat import router as chat_router
from app.routes.upload import router as upload_router
from app.services.firebase_connection import firebase_connection
from app.services.phi_service import phi_service

setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.phi_warmup_on_start and settings.phi_anonymization_enabled:
        phi_service._ensure_engine()
    if settings.firebase_enabled:
        firebase_connection.is_available
    yield


app = FastAPI(title="ARYVV Health Bot API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat_router)
app.include_router(upload_router)


@app.get("/")
async def root():
    return {"message": "ARYVV Health Bot API", "docs": "/docs"}

@app.get("/api/debug/cors")
async def debug_cors():
    return {"cors_origins": settings.cors_origin_list}
