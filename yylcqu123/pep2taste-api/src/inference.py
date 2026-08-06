import hashlib
import os

from src.preprocessing import clean_sequence, validate_sequence
from src.schemas import PredictionResult

try:
    from src.bitter_ensemble import BitterFusionStackingModel, get_bitter_model
except Exception as exc:  # pragma: no cover - keeps umami/placeholder API usable if heavy deps are missing.
    BitterFusionStackingModel = None
    get_bitter_model = None
    _BITTER_IMPORT_ERROR = str(exc)
else:
    _BITTER_IMPORT_ERROR = ""

try:
    from src.umami_ensemble import UmamiThreePLMLoRAEnsemble, get_umami_model
except Exception as exc:  # pragma: no cover - keeps bitter/placeholder API usable if heavy deps are missing.
    UmamiThreePLMLoRAEnsemble = None
    get_umami_model = None
    _UMAMI_IMPORT_ERROR = str(exc)
else:
    _UMAMI_IMPORT_ERROR = ""

MODEL_STATUS = {
    "bitter": "ESM2_t33_MLP, AA_LGBM, FP_CatBoost, and Bitter_Stacking available" if not _BITTER_IMPORT_ERROR else f"unavailable: {_BITTER_IMPORT_ERROR}",
    "umami": "ESM2_LoRA, PepBERT_LoRA, ProtT5_LoRA, and Umami_LoRA available" if not _UMAMI_IMPORT_ERROR else f"unavailable: {_UMAMI_IMPORT_ERROR}",
}
if BitterFusionStackingModel is not None:
    MODEL_STATUS["bitter_artifacts"] = BitterFusionStackingModel.artifacts_status()
if UmamiThreePLMLoRAEnsemble is not None:
    MODEL_STATUS["umami_artifacts"] = UmamiThreePLMLoRAEnsemble.artifacts_status()


def deterministic_placeholder_score(sequence: str, task: str) -> float:
    sequence = clean_sequence(sequence)
    n = len(sequence)
    hydrophobic = sum(sequence.count(aa) for aa in "AILMFWYVP") / n
    charged = sum(sequence.count(aa) for aa in "DEKRH") / n
    acidic = sum(sequence.count(aa) for aa in "DE") / n
    glypro = sum(sequence.count(aa) for aa in "GP") / n
    aromatic = sum(sequence.count(aa) for aa in "FWY") / n
    polar = sum(sequence.count(aa) for aa in "STNQ") / n

    seed = int(hashlib.md5((task + sequence).encode("utf-8")).hexdigest()[:8], 16)
    jitter = ((seed % 1000) / 1000 - 0.5) * 0.06

    if task == "bitter":
        score = 0.20 + 0.55 * hydrophobic + 0.15 * aromatic + 0.07 * glypro - 0.05 * acidic + jitter
    else:
        score = 0.18 + 0.36 * acidic + 0.17 * polar + 0.14 * hydrophobic + 0.08 * charged + jitter

    return round(max(0.01, min(0.99, float(score))), 4)


def predict_sequences(
    sequences: list[str],
    task: str,
    threshold: float,
    method: str | None = None,
) -> list[PredictionResult]:
    task = (task or "").strip().lower()
    if task not in {"bitter", "umami"}:
        raise ValueError("Task must be 'bitter' or 'umami'.")

    if task == "bitter" and get_bitter_model is not None:
        if os.getenv("BITTER_USE_REAL_MODEL", "1").strip().lower() not in {"0", "false", "no", "off"}:
            return [PredictionResult(**item) for item in get_bitter_model().predict(sequences, threshold, method)]

    if task == "umami" and get_umami_model is not None:
        if os.getenv("UMAMI_USE_REAL_MODEL", "1").strip().lower() not in {"0", "false", "no", "off"}:
            return [PredictionResult(**item) for item in get_umami_model().predict(sequences, threshold, method)]

    positive_label = "Bitter" if task == "bitter" else "Umami"
    negative_label = "Non-bitter" if task == "bitter" else "Non-umami"
    results = []

    for raw_sequence in sequences:
        sequence = clean_sequence(raw_sequence)
        valid, reason = validate_sequence(sequence)
        if not valid:
            raise ValueError(f"Invalid sequence '{raw_sequence}': {reason}")

        probability = deterministic_placeholder_score(sequence, task)
        label = positive_label if probability >= threshold else negative_label
        results.append(
            PredictionResult(
                sequence=sequence,
                length=len(sequence),
                probability=probability,
                threshold=threshold,
                label=label,
            )
        )

    return results
