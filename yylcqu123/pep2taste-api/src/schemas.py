from pydantic import BaseModel, Field


class PredictRequest(BaseModel):
    sequences: list[str] = Field(..., min_length=1)
    task: str = Field(..., description="Prediction task: bitter or umami.")
    threshold: float = Field(0.5, ge=0.0, le=1.0)
    method: str | None = Field(
        None,
        description="Optional model method for bitter or umami prediction.",
    )


class PredictionResult(BaseModel):
    sequence: str
    length: int
    probability: float
    threshold: float
    label: str
    method: str | None = None
    aa_lgbm_probability: float | None = None
    fp_catboost_probability: float | None = None
    esm2_t33_mlp_probability: float | None = None
    bitter_stacking_probability: float | None = None
    esm2_probability: float | None = None
    pepbert_probability: float | None = None
    prott5_probability: float | None = None
    umami_lora_probability: float | None = None
    softvoting_gridoof_mcc_probability: float | None = None
    logistic_stacking_probability: float | None = None
    softvoting_equal_probability: float | None = None


class PredictResponse(BaseModel):
    results: list[PredictionResult]
