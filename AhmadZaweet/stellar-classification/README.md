---
title: Stellar Classification
emoji: 🌌
colorFrom: indigo
colorTo: blue
sdk: gradio
sdk_version: "6.10.0"
python_version: "3.12"
app_file: app.py
pinned: false
---

![Stellar Classification Cover Image](images/stellar-classfication-cover-image.png)

# Stellar Classification

[![pipeline status](https://gitlab.com/AhmadZaweet/stellar-classification/badges/main/pipeline.svg)](https://gitlab.com/AhmadZaweet/stellar-classification/-/commits/main)
[![coverage report](https://gitlab.com/AhmadZaweet/stellar-classification/badges/main/coverage.svg)](https://gitlab.com/AhmadZaweet/stellar-classification/-/commits/main)
[![Hugging Face Spaces](https://img.shields.io/badge/%F0%9F%A4%97%20Live%20Demo-Hugging%20Face-FFD21E)](https://huggingface.co/spaces/AhmadZaweet/stellar-classification)

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![LightGBM](https://img.shields.io/badge/LightGBM-A03333?style=for-the-badge&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-F7931E?style=for-the-badge&logo=scikit-learn&logoColor=white)
![ONNX Runtime](https://img.shields.io/badge/ONNX%20Runtime-005CED?style=for-the-badge&logo=onnx&logoColor=white)
![Pandas](https://img.shields.io/badge/Pandas-150458?style=for-the-badge&logo=pandas&logoColor=white)
![Gradio](https://img.shields.io/badge/Gradio-F97316?style=for-the-badge&logo=gradio&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![pytest](https://img.shields.io/badge/pytest-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white)

## Table of Contents

- [Overview](#-overview)
- [Key Features](#-key-features)
- [Dataset](#-dataset)
  - [Input Features](#input-features)
  - [Target Classes](#target-classes)
- [Methodology](#-methodology)
  - [Preprocessing Pipeline](#preprocessing-pipeline)
- [Results](#-results)
  - [Model Comparison](#model-comparison)
  - [Deployed Model](#deployed-model)
- [Inference Architecture](#-inference-architecture)
  - [Dual Backend](#dual-backend)
  - [Export Parity Verification](#export-parity-verification)
- [Model Card](#-model-card)
- [Project Structure](#-project-structure)
- [Getting Started](#-getting-started)
  - [Prerequisites](#-prerequisites)
  - [Local Development Setup](#-local-development-setup)
  - [Running with Docker](#-running-with-docker)
- [Available Commands](#-available-commands)
- [Python API](#-python-api)
- [Demo](#-demo)
- [Testing](#-testing)
- [Contributing](#-contributing)
- [License](#-license)
- [Acknowledgments](#-acknowledgments)

---

## 📖 Overview

A production-shaped classification pipeline that distinguishes **galaxies, stars, and quasars** from Sloan Digital Sky Survey photometric measurements.

The modelling itself is deliberately unexotic — gradient-boosted trees on five features. What the repository is actually about is everything downstream of a trained model: exporting it to a portable format and _proving_ the export is faithful, serving it behind a swappable backend interface, documenting its limitations honestly in a model card, and shipping it as a container with a live demo rather than leaving it in a notebook.

## ✨ Key Features

- **Dual Inference Backends** — the same predictor interface runs on either native LightGBM or ONNX Runtime, selected by configuration rather than code change.
- **Verified ONNX Export** — the export script asserts numerical parity against the source estimator before writing the file; a lossy conversion fails loudly instead of shipping silently.
- **Published Model Card** — dataset provenance, preprocessing steps, performance, known limitations, and ethical considerations documented in [`MODEL_CARD.md`](MODEL_CARD.md).
- **Reproducible Preprocessing** — outlier removal, class balancing, and scaling are specified with their exact parameters and random seeds.
- **Typed and Linted** — `ruff` for linting and formatting, `mypy` for static typing, both enforced via pre-commit hooks and CI.
- **Containerised** — Docker image and Compose setup for both the CLI and the demo UI.
- **Interactive Demo** — a Gradio interface for single and batch predictions, deployed on Hugging Face Spaces.

## 📊 Dataset

Sourced from the **Sloan Digital Sky Survey, Data Release 18**. The raw survey export carries positional coordinates and observation metadata alongside the photometric bands; only the bands and redshift survive preprocessing.

### Input Features

| Feature    | Description                                              |
| ---------- | -------------------------------------------------------- |
| `g`        | Green filter magnitude                                   |
| `r`        | Red filter magnitude                                     |
| `i`        | Near-infrared filter magnitude                           |
| `z`        | Infrared filter magnitude                                |
| `redshift` | Redshift — wavelength increase due to recession velocity |

> `alpha`, `delta`, `u`, and survey metadata columns (`plate`, `MJD`, `*_ID`) are dropped during preprocessing; they carry no classification signal and risk leaking observation-batch artefacts into the model.

### Target Classes

| Class      | ID  | Description                                               |
| ---------- | --- | --------------------------------------------------------- |
| **GALAXY** | 0   | Extended sources — gravitationally bound systems of stars |
| **STAR**   | 1   | Point sources within the Milky Way                        |
| **QSO**    | 2   | Quasars — extremely luminous active galactic nuclei       |

## 🔬 Methodology

### Preprocessing Pipeline

| Step | Operation        | Parameters                                                                         |
| ---- | ---------------- | ---------------------------------------------------------------------------------- |
| 1    | Column removal   | Drop `*_ID` suffix columns and metadata (`plate`, `MJD`)                           |
| 2    | Outlier removal  | Local Outlier Factor — `n_neighbors=20`, threshold `−1.5`                          |
| 3    | Class balancing  | SMOTEENN — SMOTE oversampling followed by ENN boundary cleaning, `random_state=42` |
| 4    | Train/test split | 60/40, stratified by class                                                         |
| 5    | Feature scaling  | MinMaxScaler to `[0, 1]`, fitted on train and applied to test                      |

Scaling is fitted on the training split only — the test split is transformed with the training statistics, never re-fitted, so no test-set information leaks into the transform.

## 📈 Results

### Model Comparison

Six estimators were evaluated on the held-out 40% test split after balancing:

| Model                | Accuracy   | Precision  | Recall     |
| -------------------- | ---------- | ---------- | ---------- |
| Logistic Regression  | ~98.1%     | ~98.1%     | ~98.1%     |
| Linear SVC           | ~97.5%     | ~97.6%     | ~97.5%     |
| Decision Tree        | ~98.5%     | ~98.5%     | ~98.5%     |
| LightGBM (finetuned) | ~98.7%     | ~98.7%     | ~98.7%     |
| **LightGBM**         | **~99.2%** | **~99.2%** | **~99.2%** |
| Random Forest        | ~99.5%     | ~99.5%     | ~99.5%     |

`redshift` is the dominant discriminator across every model, with the photometric bands providing complementary signal — particularly for separating quasars from galaxies at intermediate redshifts.

### Deployed Model

**The shipped artefact is the LightGBM classifier (~99.2%), not the Random Forest.** Random Forest scored marginally higher in evaluation; LightGBM is what the served pipeline, the ONNX export, and the demo all run.

LightGBM was selected for deployment over the marginally higher-scoring Random Forest based on engineering judgment about robustness and generalisation rather than the validation accuracy alone. The ~0.3pp gap on this dataset was not treated as decisive.

Per-class F1 on the deployed model, together with the full confusion matrix and learning curves, is recorded in [`MODEL_CARD.md`](MODEL_CARD.md) and `stellar-classification.ipynb`.

## ⚙️ Inference Architecture

### Dual Backend

`StellarPredictor` wraps two private backend implementations behind one interface:

| Backend            | Runtime                 | Use case                                       |
| ------------------ | ----------------------- | ---------------------------------------------- |
| `_LightGbmBackend` | LightGBM + scikit-learn | Training parity, local experimentation         |
| `_OnnxBackend`     | ONNX Runtime            | Portable deployment without the training stack |

The active backend is chosen by `config/config.yaml`:

```yaml
model:
  path: "models/LGBMClassifier.bz2"
  onnx_path: "models/LGBMClassifier.onnx"
  engine: "onnx"
```

The ONNX backend normalises across output shapes — depending on export options, ONNX Runtime returns either a 2D ndarray or a list of per-class probability dicts — so callers see a consistent result regardless of how the graph was produced.

### Export Parity Verification

`scripts/export_onnx.py` does not simply convert and write. It converts with `skl2onnx` + `onnxmltools` (opset 18, `ai.onnx.ml` 3), then runs `verify_parity()`: **32 random float32 samples are pushed through both the LightGBM estimator and the ONNX graph, and every prediction must match exactly before the file is written to disk.**

This matters because ONNX conversion of tree ensembles is not always lossless — float precision and threshold representation can shift decision boundaries on edge samples. Verifying parity turns a silent accuracy regression into a failed build step.

```bash
make export-onnx
```

## 📋 Model Card

[`MODEL_CARD.md`](MODEL_CARD.md) documents the model beyond its accuracy number:

- **Dataset** provenance and composition
- **Features** and the reasoning behind exclusions
- **Preprocessing** steps with exact parameters
- **Performance** including per-class F1
- **Export formats** with opset versions and runtime requirements
- **Known limitations** — where the model should not be trusted
- **Ethical considerations**
- **Citation**

## 📂 Project Structure

```text
stellar-classification/
├── src/
│   ├── inference.py            # StellarPredictor + LightGBM/ONNX backends
│   ├── ui_assets.py            # Gradio interface components
│   └── utils.py                # Shared helpers
├── scripts/
│   └── export_onnx.py          # ONNX conversion + parity verification
├── models/
│   ├── LGBMClassifier.bz2      # joblib-serialised estimator
│   └── LGBMClassifier.onnx     # ONNX graph (opset 18)
├── data/
│   └── sdss-18-classification.csv
├── config/
│   └── config.yaml             # Model paths and backend selection
├── tests/
│   ├── test_inference.py
│   ├── test_onnx_export.py
│   └── test_utils.py
├── stellar-classification.ipynb   # Exploration, training, evaluation
├── app.py                      # Gradio demo entry point
├── main.py                     # CLI entry point
├── MODEL_CARD.md
├── Makefile
├── ruff.toml / mypy.ini        # Lint + type configuration
├── .pre-commit-config.yaml
├── docker-compose.yml
└── Dockerfile
```

## 🚀 Getting Started

### 📦 Prerequisites

| Tool                   | Purpose                                                   | Recommended |
| ---------------------- | --------------------------------------------------------- | ----------- |
| `Python`               | Runtime                                                   | `3.12`      |
| `Mamba` / `Micromamba` | Environment manager — every `make` target runs through it | latest      |
| `git` + `git-lfs`      | Version control (dataset is LFS-tracked)                  | latest      |
| `Docker`               | Containerisation (optional)                               | latest      |

> The dataset is stored via Git LFS. Run `git lfs install && git lfs pull` after cloning, or the CSV will be a pointer file.

### 🖥️ Local Development Setup

```bash
git clone https://gitlab.com/AhmadZaweet/stellar-classification.git
cd stellar-classification
git lfs pull
make install-dev
make test
make demo                    # http://localhost:7860
```

### 🐳 Running with Docker

```bash
make docker                  # build and run the demo container
make docker-cli              # run the CLI in a container
```

## ✔️ Available Commands

| Command            | Description                                       |
| ------------------ | ------------------------------------------------- |
| `make install`     | Install runtime dependencies                      |
| `make install-dev` | Install runtime + development dependencies        |
| `make test`        | Run the test suite with coverage                  |
| `make lint`        | Lint with ruff                                    |
| `make lint-fix`    | Lint and auto-fix                                 |
| `make types`       | Type-check with mypy                              |
| `make run`         | Run the CLI                                       |
| `make demo`        | Launch the Gradio demo                            |
| `make export-onnx` | Re-export the ONNX model with parity verification |
| `make docker`      | Build and run the demo container                  |
| `make docker-cli`  | Build and run the CLI container                   |
| `make clean`       | Remove build and cache artefacts                  |

## 💻 Python API

```python
from src.inference import StellarPredictor
from src.utils import load_config

predictor = StellarPredictor(load_config())  # backend chosen by config["model"]["engine"]

# Single sample — dict or DataFrame, predict() reorders columns to match config["features"]
predictor.predict({"g": 18.2, "r": 17.4, "i": 17.0, "z": 16.8, "redshift": 0.42})
# → ["GALAXY"]

# Batch inference — same predict(), just pass a DataFrame
predictor.predict(df)

# Labels with per-class confidence, as used by the Gradio demo
predictor.predict_with_proba({"g": 18.2, "r": 17.4, "i": 17.0, "z": 16.8, "redshift": 0.42})
# → (["GALAXY"], [{"GALAXY": 0.98, "STAR": 0.01, "QSO": 0.01}])
```

Switching from ONNX to native LightGBM requires no code change — set `engine: "lightgbm"` in `config/config.yaml`.

## 🎮 Demo

A hosted Gradio interface supports single-sample entry and batch CSV upload, returning predicted class and per-class probabilities.

Run it locally with `make demo`, then open <http://localhost:7860>.

## 🧪 Testing

```bash
make test
pytest tests/test_inference.py -v
```

The suite covers the predictor across both backends, the ONNX export path including its parity assertion, and shared utilities. Linting and type checks run in the same CI pipeline, and pre-commit hooks catch both before a commit lands.

## 🤝 Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Install the pre-commit hooks with `pre-commit install` — ruff and mypy run automatically on staged files.

## 📜 License

GPL-3.0. See [LICENSE](LICENSE) for the full text.

## 🙌 Acknowledgments

- [Sloan Digital Sky Survey](https://www.sdss.org/) — Data Release 18
- [LightGBM](https://lightgbm.readthedocs.io/) — gradient boosting framework
- [ONNX](https://onnx.ai/) and [ONNX Runtime](https://onnxruntime.ai/) — portable model representation and inference
- [Gradio](https://gradio.app/) — demo interface
