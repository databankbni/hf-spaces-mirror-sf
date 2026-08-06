---
title: Pep2Taste API
sdk: docker
app_port: 7860
---

# Pep2Taste API

FastAPI backend for deploying Pep2Taste prediction models on Hugging Face Spaces.

## Endpoints

- `GET /health`: service and model status check.
- `POST /predict`: peptide taste prediction API used by the Streamlit frontend.

## Request Format

```json
{
  "sequences": ["GLLGFLG", "EEEEEL"],
  "task": "bitter",
  "threshold": 0.5
}
```

`task` should be `bitter` or `umami`.

## Response Format

```json
{
  "results": [
    {
      "sequence": "GLLGFLG",
      "length": 7,
      "probability": 0.8123,
      "threshold": 0.5,
      "label": "Bitter"
    }
  ]
}
```

## Local Test

```powershell
cd hf_backend
python -m pip install -r requirements.txt
python -m uvicorn app:app --host 0.0.0.0 --port 7860
```

Then test:

```powershell
Invoke-RestMethod `
  -Uri "http://127.0.0.1:7860/predict" `
  -Method Post `
  -ContentType "application/json" `
  -Body '{"sequences":["GLLGFLG"],"task":"bitter","threshold":0.5}'
```

## Included Models

The backend includes the deployed Bitter-Fusion stacking model:

- `ESM2_t33_MLP`: ESM2-t33 mean embeddings with five-fold MLP classifiers.
- `AA_LGBM`: AAC, QSOrder, DDE, and AAindex1 descriptors with five-fold LightGBM models.
- `FP_CatBoost`: FCFP4 count fingerprints with five-fold CatBoost models.
- `Bitter_Stacking`: COMBO_037 linear-SVM stacking over the averaged PLM, AA, and FP branch probabilities.

It also includes the Umami ThreePLM-LoRA ensemble:

- `ESM2`
- `PepBERT`
- `ProtT5`
- `SoftVoting_GridOOF_MCC`
- `LogisticStacking`

The API uses the real models by default. To temporarily use the lightweight placeholder during debugging, set:

```text
BITTER_USE_REAL_MODEL=0
UMAMI_USE_REAL_MODEL=0
```

## Bitter Model Artifacts

Expected layout:

```text
models/bitter/
  bitter_stacking/
    feature_config/
      aa_feature_names.txt
      aaindex1_record_codes.npy
      aaindex1_metadata.json
    metrics/
      manifest.json
      oof_metrics_7.csv
      independent_test_metrics_7.csv
    model_artifacts/
      aa_lgbm_fold*.joblib
      fp_catboost_fold*.cbm
      plm_mlp_fold*.pt
      plm_scaler_fold*.joblib
      meta_linear_svm_plm_aa_fp.joblib
```

The ESM2-t33 backbone is not stored in this repository. By default, the backend uses `facebook/esm2_t33_650M_UR50D` at runtime. For local offline testing, set `BITTER_ESM2_PRETRAINED_NAME` to a local Transformers-format directory.

## Umami Model Artifacts

Expected layout:

```text
models/umami/
  checkpoints/
    esm2_final_full_model.pth
    pepbert_final_full_model.pt
    prott5_final_full_model.pth
  ensemble/
    ensemble_three_plm_lora_config.csv
    logistic_stacking_meta_model.joblib
  pretrained/
    PepBERT-large-UniParc/
      config.py
      model.py
      tokenizer.json
      tmodel_17.pt
```

`PepBERT-large-UniParc` is a custom local backbone, so it is included under `models/umami/pretrained/`.

ESM2 and ProtT5 are not copied by default because their pretrained backbones are larger. The backend will use:

- `facebook/esm2_t12_35M_UR50D` when `models/umami/pretrained/esm2_t12_35M_UR50D/config.json` is absent.
- `Rostlab/prot_t5_xl_half_uniref50-enc` when `models/umami/pretrained/prot_t5_xl_half_uniref50-enc/config.json` is absent.

If you want fully offline deployment, place those pretrained folders under `models/umami/pretrained/` with Git LFS.

## Runtime Options

Environment variables:

```text
BITTER_USE_REAL_MODEL=1
BITTER_FORCE_CPU=0
BITTER_BATCH_SIZE=16
UMAMI_USE_REAL_MODEL=1
UMAMI_FINAL_METHOD=LogisticStacking
```

`UMAMI_FINAL_METHOD` can be:

- `LogisticStacking`
- `SoftVoting_GridOOF_MCC`
- `SoftVoting_Equal`
- `auto`

The API response always includes branch probabilities and both ensemble probabilities when available. The frontend uses the unified `probability` field.

## Hugging Face Notes

Use Git LFS before pushing model artifacts:

```bash
git lfs install
git lfs track "*.pt" "*.pth" "*.bin" "*.safetensors" "*.joblib" "*.model"
```

ProtT5 is large. A CPU Space may be slow or run out of memory; GPU hardware is recommended for the full ThreePLM-LoRA backend.
