from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from src.inference import MODEL_STATUS, predict_sequences
from src.schemas import PredictRequest, PredictResponse


app = FastAPI(
    title="Pep2Taste API",
    description="Prediction API for Bitter-Fusion and Umami-LoRA peptide taste models.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "models": MODEL_STATUS,
    }


@app.post("/predict", response_model=PredictResponse, response_model_exclude_none=True)
def predict(request: PredictRequest) -> PredictResponse:
    try:
        results = predict_sequences(
            sequences=request.sequences,
            task=request.task,
            threshold=request.threshold,
            method=request.method,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return PredictResponse(results=results)
