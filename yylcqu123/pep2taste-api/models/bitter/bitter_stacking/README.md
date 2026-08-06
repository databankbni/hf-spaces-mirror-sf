# Bitter-Stacking Deployment Package

This directory contains the runtime artifacts for the Bitter-Fusion prediction API.

## Methods

- `AA_LGBM`: AAC + QSOrder + DDE + AAindex1 descriptors with LightGBM.
- `FP_CatBoost`: RDKit FCFP4 count fingerprints with CatBoost.
- `ESM2_t33_MLP`: ESM2-t33 mean embeddings with a PyTorch MLP.
- `Bitter_Stacking`: COMBO_037 linear-SVM stacking over five-fold averaged PLM, AA, and FP branch probabilities.

## Layout

- `model_artifacts/`: five-fold LightGBM models, CatBoost `.cbm` models, MLP checkpoints, PLM scalers, and the stacking SVM.
- `feature_config/`: feature names and AAindex record-code metadata required to reproduce the training feature order.
- `metrics/`: manifest plus OOF and independent-test metrics for traceability.

The ESM2-t33 backbone is loaded from Hugging Face Hub at runtime using
`facebook/esm2_t33_650M_UR50D`; it is intentionally not stored in this repository.
