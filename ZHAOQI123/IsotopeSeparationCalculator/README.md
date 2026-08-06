---
title: Fractional Extraction Cascade Platform
emoji: 🧪
colorFrom: blue
colorTo: green
sdk: gradio
sdk_version: "6.20.0"
python_version: "3.11"
app_file: app.py
---

# Fractional Extraction Cascade Platform

This Space runs the fractional extraction cascade simulator and reverse-design tool.

The Space is pinned consistently to Gradio 6.20.0. The `requirements.txt` file must not request a conflicting Gradio version.

## Local startup

```powershell
python -m pip install -r requirements.txt
python app.py
```

The application listens on `0.0.0.0` and uses the `PORT` environment variable when supplied. The default local port is `7860`.

## If the Space shows a build error

Check that the repository contains `app.py`, `requirements.txt`, and this README at its root. If the log reports a Gradio conflict, remove any additional requirement such as `gradio<6` or `gradio>=4.44,<6`; the only Gradio requirement should be `gradio==6.20.0`.
