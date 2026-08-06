---
title: Employee Attrition Predictor
emoji: 📉
colorFrom: blue
colorTo: red
sdk: gradio
sdk_version: 6.20.0
app_file: app.py
pinned: false
---

# Employee Attrition Predictor

A logistic regression model that estimates the probability an employee will
leave, given role, compensation, work arrangement, and wellbeing inputs.

The model's decision threshold (not the default 0.5) was tuned using a
precision-recall curve to favor **recall** — it intentionally flags at-risk
employees generously rather than minimizing false alarms.

## Files

- `app.py` — Gradio interface
- `model.pkl` — fitted pipeline (preprocessing + logistic regression),
  wrapped in a custom threshold classifier
- `preprocessing.py` — feature engineering / encoding functions referenced
  by the pickled pipeline
- `threshold_classifier.py` — custom wrapper class applying the tuned
  decision threshold, referenced by the pickled pipeline
- `requirements.txt` — pinned to the exact library versions the model was
  trained with (scikit-learn version mismatches will break unpickling)
