from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from model_service import get_restorer


class RestoreRequest(BaseModel):
    text: str = Field(..., min_length=1, examples=["Ne otore akpo na o havwo reghe reghe feefe."])


class RestoreResponse(BaseModel):
    input: str
    normalized_input: str
    restored: str
    grapheme_count: int
    processed_grapheme_count: int | None = None
    truncated: bool


app = FastAPI(
    title="Okpe Tone Restoration API",
    description="BiLSTM model API for restoring Okpe tone marks and diacritics.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR = Path(__file__).resolve().parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/model-info", tags=["model"])
def model_info() -> dict:
    return get_restorer().info()


@app.post("/restore", response_model=RestoreResponse, tags=["inference"])
def restore_tone_marks(payload: RestoreRequest) -> dict:
    try:
        return get_restorer().restore(payload.text)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Inference failed: {exc}") from exc
