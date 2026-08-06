"""Content constants for the Stellar Classification Gradio demo.

Pure-Python content layer: Markdown strings, HTML blocks, and data tables used
by app.py. HTML blocks use inline styles only — no global CSS.
"""

# ── Class metadata ───────────────────────────────────────────────────────────

CLASS_META: dict[str, dict[str, str]] = {
    "GALAXY": {
        "icon": "🌌",
        "desc": (
            "A gravitationally bound system of stars, gas, dust, and dark matter. "
            "Galaxies show extended morphology and moderate redshift values in SDSS photometry."
        ),
    },
    "STAR": {
        "icon": "⭐",
        "desc": (
            "A point-source object within the Milky Way. Stars display near-zero redshift "
            "and consistent, bright magnitudes across all photometric bands."
        ),
    },
    "QSO": {
        "icon": "⚡",
        "desc": (
            "A quasi-stellar object — an extremely luminous active galactic nucleus "
            "powered by a supermassive black hole. Characterised by high redshift "
            "and extreme luminosity."
        ),
    },
}


HEADER_MD = """\
# 🛰️ Stellar Object Classifier

Classify celestial objects as **Galaxy**, **Star**, or **Quasar (QSO)** using a \
LightGBM model trained on **100,000 observations** from the \
[Sloan Digital Sky Survey (SDSS DR18)](https://www.sdss.org/dr18/), \
served via **ONNX Runtime** for fast, dependency-free inference.
"""


CLASSIFIER_INTRO_MD = """\
Adjust the photometric filter magnitudes and redshift value below, \
then click **Classify Object** to run real-time inference through the ONNX model. \
The prediction panel shows the classified object type along with \
confidence probabilities across all three classes.
"""

OVERVIEW_INTRO_MD = """\
## What This Project Does

This project classifies celestial objects from telescope survey data. Given five \
photometric measurements from the SDSS telescope, the model distinguishes between \
three fundamental object types:
"""

CLASS_CARDS_HTML = """\
<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));
            gap:16px;padding:12px 4px">
  <div style="background:var(--block-background-fill);border:1px solid #9b6bdf;border-radius:10px;padding:20px">
    <div style="font-size:2rem;margin-bottom:10px">🌌</div>
    <div style="color:var(--body-text-color);font-weight:700;font-size:16px">Galaxy</div>
    <div style="color:var(--body-text-color-subdued);font-size:12px;margin-top:8px;line-height:1.6">
      Gravitationally bound systems of stars, gas, dust, and dark matter.
      Extended morphology with moderate redshift in SDSS photometry.
    </div>
    <div style="margin-top:14px;padding:5px 10px;background:var(--background-fill-primary);border-radius:6px;
                color:#9b6bdf;font-size:11px;font-weight:700;letter-spacing:.5px;
                display:inline-block">Moderate redshift</div>
  </div>
  <div style="background:var(--block-background-fill);border:1px solid #d4931a;border-radius:10px;padding:20px">
    <div style="font-size:2rem;margin-bottom:10px">⭐</div>
    <div style="color:var(--body-text-color);font-weight:700;font-size:16px">Star</div>
    <div style="color:var(--body-text-color-subdued);font-size:12px;margin-top:8px;line-height:1.6">
      Point-source objects within the Milky Way. Consistent, bright magnitudes
      across all photometric bands.
    </div>
    <div style="margin-top:14px;padding:5px 10px;background:var(--background-fill-primary);border-radius:6px;
                color:#d4931a;font-size:11px;font-weight:700;letter-spacing:.5px;
                display:inline-block">Near-zero redshift</div>
  </div>
  <div style="background:var(--block-background-fill);border:1px solid #e05c3a;border-radius:10px;padding:20px">
    <div style="font-size:2rem;margin-bottom:10px">⚡</div>
    <div style="color:var(--body-text-color);font-weight:700;font-size:16px">QSO</div>
    <div style="color:var(--body-text-color-subdued);font-size:12px;margin-top:8px;line-height:1.6">
      Quasi-Stellar Objects — extremely luminous active galactic nuclei
      powered by supermassive black holes.
    </div>
    <div style="margin-top:14px;padding:5px 10px;background:var(--background-fill-primary);border-radius:6px;
                color:#e05c3a;font-size:11px;font-weight:700;letter-spacing:.5px;
                display:inline-block">High redshift · Extreme luminosity</div>
  </div>
</div>
"""

WHY_IT_MATTERS_HTML = """\
<div style="background:var(--block-background-fill);border-left:4px solid #3ecfa0;border-radius:0 8px 8px 0;
            padding:16px 20px;margin:8px 0">
  <div style="color:#3ecfa0;font-size:11px;font-weight:700;letter-spacing:1px;
              margin-bottom:8px">WHY IT MATTERS</div>
  <div style="color:var(--body-text-color);font-size:14px;line-height:1.6">
    The SDSS has catalogued <strong style="color:var(--body-text-color)">hundreds of millions</strong>
    of objects. Manual classification is impossible at this scale. This classifier
    automates the process with <strong style="color:#3ecfa0">99%+ accuracy</strong>,
    enabling astronomers to focus on analysis rather than labelling.
  </div>
</div>
"""

WORKFLOW_HTML = """\
<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));
            gap:10px;padding:12px 4px">
  <div style="background:var(--block-background-fill);border:1px solid var(--block-border-color);border-radius:8px;
              padding:12px 14px;display:flex;gap:12px;align-items:flex-start">
    <div style="color:#3ecfa0;font-weight:700;font-size:12px;min-width:22px;
                margin-top:2px;letter-spacing:.5px">01</div>
    <div>
      <div style="color:var(--body-text-color);font-weight:600;font-size:13px">Data Acquisition</div>
      <div style="color:var(--body-text-color-subdued);font-size:12px;margin-top:3px">SDSS DR18 — 100K observations</div>
    </div>
  </div>
  <div style="background:var(--block-background-fill);border:1px solid var(--block-border-color);border-radius:8px;
              padding:12px 14px;display:flex;gap:12px;align-items:flex-start">
    <div style="color:#3d8ef0;font-weight:700;font-size:12px;min-width:22px;
                margin-top:2px;letter-spacing:.5px">02</div>
    <div>
      <div style="color:var(--body-text-color);font-weight:600;font-size:13px">Exploratory Analysis</div>
      <div style="color:var(--body-text-color-subdued);font-size:12px;margin-top:3px">Statistical outlier detection (LOF)</div>
    </div>
  </div>
  <div style="background:var(--block-background-fill);border:1px solid var(--block-border-color);border-radius:8px;
              padding:12px 14px;display:flex;gap:12px;align-items:flex-start">
    <div style="color:#9b6bdf;font-weight:700;font-size:12px;min-width:22px;
                margin-top:2px;letter-spacing:.5px">03</div>
    <div>
      <div style="color:var(--body-text-color);font-weight:600;font-size:13px">Class Balancing</div>
      <div style="color:var(--body-text-color-subdued);font-size:12px;margin-top:3px">SMOTEENN oversampling</div>
    </div>
  </div>
  <div style="background:var(--block-background-fill);border:1px solid var(--block-border-color);border-radius:8px;
              padding:12px 14px;display:flex;gap:12px;align-items:flex-start">
    <div style="color:#d4931a;font-weight:700;font-size:12px;min-width:22px;
                margin-top:2px;letter-spacing:.5px">04</div>
    <div>
      <div style="color:var(--body-text-color);font-weight:600;font-size:13px">Model Selection</div>
      <div style="color:var(--body-text-color-subdued);font-size:12px;margin-top:3px">5 algorithm families evaluated</div>
    </div>
  </div>
  <div style="background:var(--block-background-fill);border:1px solid var(--block-border-color);border-radius:8px;
              padding:12px 14px;display:flex;gap:12px;align-items:flex-start">
    <div style="color:#e05c3a;font-weight:700;font-size:12px;min-width:22px;
                margin-top:2px;letter-spacing:.5px">05</div>
    <div>
      <div style="color:var(--body-text-color);font-weight:600;font-size:13px">Hyperparameter Tuning</div>
      <div style="color:var(--body-text-color-subdued);font-size:12px;margin-top:3px">Cross-validated grid search</div>
    </div>
  </div>
  <div style="background:var(--block-background-fill);border:1px solid var(--block-border-color);border-radius:8px;
              padding:12px 14px;display:flex;gap:12px;align-items:flex-start">
    <div style="color:#3ecfa0;font-weight:700;font-size:12px;min-width:22px;
                margin-top:2px;letter-spacing:.5px">06</div>
    <div>
      <div style="color:var(--body-text-color);font-weight:600;font-size:13px">Model Export</div>
      <div style="color:var(--body-text-color-subdued);font-size:12px;margin-top:3px">LightGBM → ONNX (opset 18)</div>
    </div>
  </div>
  <div style="background:var(--block-background-fill);border:1px solid var(--block-border-color);border-radius:8px;
              padding:12px 14px;display:flex;gap:12px;align-items:flex-start">
    <div style="color:#3d8ef0;font-weight:700;font-size:12px;min-width:22px;
                margin-top:2px;letter-spacing:.5px">07</div>
    <div>
      <div style="color:var(--body-text-color);font-weight:600;font-size:13px">Interactive Demo</div>
      <div style="color:var(--body-text-color-subdued);font-size:12px;margin-top:3px">Gradio + Docker deployment</div>
    </div>
  </div>
  <div style="background:var(--block-background-fill);border:1px solid var(--block-border-color);border-radius:8px;
              padding:12px 14px;display:flex;gap:12px;align-items:flex-start">
    <div style="color:#9b6bdf;font-weight:700;font-size:12px;min-width:22px;
                margin-top:2px;letter-spacing:.5px">08</div>
    <div>
      <div style="color:var(--body-text-color);font-weight:600;font-size:13px">CI/CD Pipeline</div>
      <div style="color:var(--body-text-color-subdued);font-size:12px;margin-top:3px">GitLab CI · lint · test · build</div>
    </div>
  </div>
</div>
"""

DATASET_MD = """\
### Data Source

**[Sloan Digital Sky Survey — Data Release 18](https://www.sdss.org/dr18/)** \
(SDSS DR18), one of the most comprehensive astronomical surveys ever conducted. \
The SDSS telescope at Apache Point Observatory, New Mexico, uses a photometric \
system with 5 optical filters (u, g, r, i, z) to capture data at different wavelengths.

### Input Features

The model uses **5 features** selected via ANOVA F-value (`SelectKBest`, k=5) \
from the full photometric catalogue:

| Feature | Band | Wavelength | Typical Range | Description |
|---------|------|------------|---------------|-------------|
| `g` | Green | 551 nm | 9 – 22 | Green filter apparent magnitude |
| `r` | Red | 658 nm | 8.5 – 22 | Red filter apparent magnitude |
| `i` | Near-IR | 806 nm | 7.5 – 22 | Near-infrared filter magnitude |
| `z` | Infrared | 900 nm | 7.5 – 22 | Infrared filter magnitude |
| `redshift` | — | — | 0 – 6 | Spectroscopic / photometric redshift |

### Class Distribution (Raw Data)

> Class imbalance is addressed during preprocessing via SMOTEENN before model training.
"""

PIPELINE_HTML = """\
<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));
            gap:12px;padding:12px 4px">
  <div style="background:var(--block-background-fill);border:1px solid var(--block-border-color);border-left:3px solid #3ecfa0;
              border-radius:8px;padding:14px">
    <div style="color:#3ecfa0;font-size:11px;font-weight:700;letter-spacing:1px">STEP 1</div>
    <div style="color:var(--body-text-color);font-weight:600;margin-top:6px;font-size:14px">Column Removal</div>
    <div style="color:var(--body-text-color-subdued);font-size:12px;margin-top:6px;line-height:1.5">
      Drop <code>*_ID</code>, <code>plate</code>, <code>MJD</code> — no predictive
      signal, risk of data leakage</div>
  </div>
  <div style="background:var(--block-background-fill);border:1px solid var(--block-border-color);border-left:3px solid #3d8ef0;
              border-radius:8px;padding:14px">
    <div style="color:#3d8ef0;font-size:11px;font-weight:700;letter-spacing:1px">STEP 2</div>
    <div style="color:var(--body-text-color);font-weight:600;margin-top:6px;font-size:14px">Outlier Removal</div>
    <div style="color:var(--body-text-color-subdued);font-size:12px;margin-top:6px;line-height:1.5">
      LOF · n_neighbors=20 · threshold=−1.5<br>Removes ~3 000 noisy samples</div>
  </div>
  <div style="background:var(--block-background-fill);border:1px solid var(--block-border-color);border-left:3px solid #9b6bdf;
              border-radius:8px;padding:14px">
    <div style="color:#9b6bdf;font-size:11px;font-weight:700;letter-spacing:1px">STEP 3</div>
    <div style="color:var(--body-text-color);font-weight:600;margin-top:6px;font-size:14px">Class Balancing</div>
    <div style="color:var(--body-text-color-subdued);font-size:12px;margin-top:6px;line-height:1.5">
      SMOTEENN · random_state=42<br>Oversample + boundary clean → ~90 000 samples</div>
  </div>
  <div style="background:var(--block-background-fill);border:1px solid var(--block-border-color);border-left:3px solid #d4931a;
              border-radius:8px;padding:14px">
    <div style="color:#d4931a;font-size:11px;font-weight:700;letter-spacing:1px">STEP 4</div>
    <div style="color:var(--body-text-color);font-weight:600;margin-top:6px;font-size:14px">Train/Test Split</div>
    <div style="color:var(--body-text-color-subdued);font-size:12px;margin-top:6px;line-height:1.5">
      60 / 40 stratified by class — representative held-out evaluation</div>
  </div>
  <div style="background:var(--block-background-fill);border:1px solid var(--block-border-color);border-left:3px solid #e05c3a;
              border-radius:8px;padding:14px">
    <div style="color:#e05c3a;font-size:11px;font-weight:700;letter-spacing:1px">STEP 5</div>
    <div style="color:var(--body-text-color);font-weight:600;margin-top:6px;font-size:14px">Feature Scaling</div>
    <div style="color:var(--body-text-color-subdued);font-size:12px;margin-top:6px;line-height:1.5">
      MinMaxScaler [0, 1] fit on train set only — no test leakage</div>
  </div>
</div>
"""

TECH_STACK_HTML = """\
<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(185px,1fr));
            gap:12px;padding:12px 4px">
  <div style="background:var(--block-background-fill);border:1px solid var(--block-border-color);border-radius:8px;padding:14px">
    <div style="color:#3ecfa0;font-size:11px;font-weight:700;letter-spacing:1px;
                margin-bottom:6px">ML FRAMEWORK</div>
    <div style="color:var(--body-text-color);font-weight:600">LightGBM 4.6</div>
    <div style="color:var(--body-text-color-subdued);font-size:12px;margin-top:4px">Gradient boosting classifier</div>
  </div>
  <div style="background:var(--block-background-fill);border:1px solid var(--block-border-color);border-radius:8px;padding:14px">
    <div style="color:#3d8ef0;font-size:11px;font-weight:700;letter-spacing:1px;
                margin-bottom:6px">INFERENCE</div>
    <div style="color:var(--body-text-color);font-weight:600">ONNX Runtime 1.20+</div>
    <div style="color:var(--body-text-color-subdued);font-size:12px;margin-top:4px">Production-optimized inference</div>
  </div>
  <div style="background:var(--block-background-fill);border:1px solid var(--block-border-color);border-radius:8px;padding:14px">
    <div style="color:#9b6bdf;font-size:11px;font-weight:700;letter-spacing:1px;
                margin-bottom:6px">DATA</div>
    <div style="color:var(--body-text-color);font-weight:600">pandas · NumPy · scikit-learn</div>
    <div style="color:var(--body-text-color-subdued);font-size:12px;margin-top:4px">Feature engineering &amp; preprocessing</div>
  </div>
  <div style="background:var(--block-background-fill);border:1px solid var(--block-border-color);border-radius:8px;padding:14px">
    <div style="color:#d4931a;font-size:11px;font-weight:700;letter-spacing:1px;
                margin-bottom:6px">BALANCING</div>
    <div style="color:var(--body-text-color);font-weight:600">imbalanced-learn</div>
    <div style="color:var(--body-text-color-subdued);font-size:12px;margin-top:4px">SMOTEENN oversampling</div>
  </div>
  <div style="background:var(--block-background-fill);border:1px solid var(--block-border-color);border-radius:8px;padding:14px">
    <div style="color:#e05c3a;font-size:11px;font-weight:700;letter-spacing:1px;
                margin-bottom:6px">WEB DEMO</div>
    <div style="color:var(--body-text-color);font-weight:600">Gradio</div>
    <div style="color:var(--body-text-color-subdued);font-size:12px;margin-top:4px">Interactive browser-based demo</div>
  </div>
  <div style="background:var(--block-background-fill);border:1px solid var(--block-border-color);border-radius:8px;padding:14px">
    <div style="color:#3ecfa0;font-size:11px;font-weight:700;letter-spacing:1px;
                margin-bottom:6px">CONTAINERISATION</div>
    <div style="color:var(--body-text-color);font-weight:600">Docker · Docker Compose</div>
    <div style="color:var(--body-text-color-subdued);font-size:12px;margin-top:4px">Reproducible deployment</div>
  </div>
  <div style="background:var(--block-background-fill);border:1px solid var(--block-border-color);border-radius:8px;padding:14px">
    <div style="color:#3d8ef0;font-size:11px;font-weight:700;letter-spacing:1px;
                margin-bottom:6px">CI/CD</div>
    <div style="color:var(--body-text-color);font-weight:600">GitLab CI</div>
    <div style="color:var(--body-text-color-subdued);font-size:12px;margin-top:4px">Lint · test · Docker build</div>
  </div>
  <div style="background:var(--block-background-fill);border:1px solid var(--block-border-color);border-radius:8px;padding:14px">
    <div style="color:#9b6bdf;font-size:11px;font-weight:700;letter-spacing:1px;
                margin-bottom:6px">CODE QUALITY</div>
    <div style="color:var(--body-text-color);font-weight:600">Ruff · mypy · pre-commit</div>
    <div style="color:var(--body-text-color-subdued);font-size:12px;margin-top:4px">Lint · format · type checking</div>
  </div>
  <div style="background:var(--block-background-fill);border:1px solid var(--block-border-color);border-radius:8px;padding:14px">
    <div style="color:#d4931a;font-size:11px;font-weight:700;letter-spacing:1px;
                margin-bottom:6px">TESTING</div>
    <div style="color:var(--body-text-color);font-weight:600">pytest</div>
    <div style="color:var(--body-text-color-subdued);font-size:12px;margin-top:4px">Unit &amp; integration tests</div>
  </div>
</div>
"""


STAT_CARDS_HTML = """\
<div style="display:flex;gap:16px;flex-wrap:wrap;padding:8px 4px 4px">
  <div style="background:var(--block-background-fill);border:1px solid #3ecfa0;border-radius:12px;
              padding:20px 28px;min-width:155px">
    <div style="font-size:2rem;font-weight:700;color:#3ecfa0;line-height:1">99.18%</div>
    <div style="color:var(--body-text-color-subdued);font-size:13px;margin-top:6px">Test Accuracy · LightGBM</div>
  </div>
  <div style="background:var(--block-background-fill);border:1px solid #9b6bdf;border-radius:12px;
              padding:20px 28px;min-width:155px">
    <div style="font-size:2rem;font-weight:700;color:#9b6bdf;line-height:1">6</div>
    <div style="color:var(--body-text-color-subdued);font-size:13px;margin-top:6px">Model Families Evaluated</div>
  </div>
  <div style="background:var(--block-background-fill);border:1px solid #3d8ef0;border-radius:12px;
              padding:20px 28px;min-width:155px">
    <div style="font-size:2rem;font-weight:700;color:#3d8ef0;line-height:1">100K</div>
    <div style="color:var(--body-text-color-subdued);font-size:13px;margin-top:6px">SDSS DR18 Observations</div>
  </div>
  <div style="background:var(--block-background-fill);border:1px solid #d4931a;border-radius:12px;
              padding:20px 28px;min-width:155px">
    <div style="font-size:2rem;font-weight:700;color:#d4931a;line-height:1">5</div>
    <div style="color:var(--body-text-color-subdued);font-size:13px;margin-top:6px">Photometric Features</div>
  </div>
</div>
"""

PERFORMANCE_MD = """\
## Model Comparison

Six model families were evaluated across multiple preprocessing strategies. \
All metrics are on the held-out **40% stratified test split** after SMOTEENN balancing. \
Best result per model family shown.
"""

RESULTS_HEADERS = [
    "Model",
    "Preprocessing",
    "Train Acc %",
    "Test Acc %",
    "Precision %",
    "Recall %",
]

RESULTS_DATA = [
    ["Random Forest", "Standardized", 99.99, 99.51, 99.52, 99.51],
    ["LightGBM", "Unprocessed", 99.30, 99.18, 99.19, 99.18],
    ["Finetuned LightGBM", "Unprocessed", 98.91, 98.73, 98.74, 98.73],
    ["Decision Tree", "Unprocessed", 98.51, 98.46, 98.50, 98.46],
    ["Logistic Regression", "Standardized", 98.15, 98.13, 98.15, 98.13],
    ["Linear SVC", "Standardized", 97.57, 97.54, 97.62, 97.54],
]


EXPORT_FORMATS_HTML = """\
<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));
            gap:16px;padding:12px 4px">
  <div style="background:var(--block-background-fill);border:1px solid #3ecfa0;border-radius:10px;padding:20px">
    <div style="color:#3ecfa0;font-weight:700;font-size:15px">
      📦 joblib (bz2)
    </div>
    <div style="margin-top:14px;display:grid;grid-template-columns:auto 1fr;
                gap:6px 12px;font-size:13px;align-items:baseline">
      <span style="color:var(--body-text-color-subdued)">File</span>
      <code style="color:var(--body-text-color);font-size:12px">models/LGBMClassifier.bz2</code>
      <span style="color:var(--body-text-color-subdued)">Runtime</span>
      <span style="color:var(--body-text-color)">LightGBM 4.6 + scikit-learn</span>
      <span style="color:var(--body-text-color-subdued)">Use case</span>
      <span style="color:var(--body-text-color)">Local inference &amp; retraining</span>
    </div>
  </div>
  <div style="background:var(--block-background-fill);border:1px solid #9b6bdf;border-radius:10px;padding:20px">
    <div style="color:#9b6bdf;font-weight:700;font-size:15px">
      ⚡ ONNX (opset 18)
    </div>
    <div style="margin-top:14px;display:grid;grid-template-columns:auto 1fr;
                gap:6px 12px;font-size:13px;align-items:baseline">
      <span style="color:var(--body-text-color-subdued)">File</span>
      <code style="color:var(--body-text-color);font-size:12px">models/LGBMClassifier.onnx</code>
      <span style="color:var(--body-text-color-subdued)">Runtime</span>
      <span style="color:var(--body-text-color)">onnxruntime ≥ 1.20</span>
      <span style="color:var(--body-text-color-subdued)">Use case</span>
      <span style="color:var(--body-text-color)">Production inference <em>(this demo)</em></span>
    </div>
  </div>
</div>
<p style="color:var(--body-text-color-subdued);font-size:12px;margin:10px 4px 0">
  ONNX export via <code>scripts/export_onnx.py</code> (skl2onnx + onnxmltools).
  Parity verified on 32 random float32 samples before write.
</p>
"""

LIMITATIONS_MD = """\
- **Photometry only** — Five broadband magnitudes + redshift. Will not generalise to \
spectroscopy or narrow-band survey data without retraining.
- **SDSS-DR18 distribution** — Trained on SDSS sky coverage (~35% of sky). Objects from \
Euclid, LSST, or surveys with different telescope systematics may shift feature distributions.
- **Bright saturation** — Magnitudes below ≈ 8 (saturated detector pixels) are outside \
the training distribution.
- **High-redshift QSOs** — Quasars at z > 5 are rare in training; confidence degrades \
at redshift extremes.
"""

ETHICS_MD = """\
This model classifies photometric observations from a public astronomical survey. \
There are no personal data, protected attributes, or sensitive use cases involved. \
The primary risk of misclassification is scientific (e.g., a QSO labelled as a GALAXY \
in a downstream catalogue) — not societal harm.
"""

CITATION_MD = """\
If you use this classifier in research, please cite the SDSS DR18 data release:

> Almeida, A. et al. (2023). *The Eighteenth Data Release of the Sloan Digital Sky \
Surveys*. ApJS, 267, 44. https://doi.org/10.3847/1538-4365/acda98
"""
