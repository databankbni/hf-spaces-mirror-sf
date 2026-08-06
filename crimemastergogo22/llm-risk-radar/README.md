---
title: LLM Risk Radar
emoji: 🎯
colorFrom: blue
colorTo: indigo
sdk: gradio
sdk_version: 5.4.0
app_file: app.py
python_version: "3.10"
pinned: false
license: apache-2.0
---

# LLM Use-Case Risk Radar

A lightweight governance tool that scores any AI/LLM use case across 5 risk dimensions before deployment, inspired by 2026 financial-services AI governance frameworks.

## Why This Exists
Most teams ship AI pilots without ever formally asking "how risky is this use case?" This tool gives a fast, structured answer.

## Risk Dimensions
- Data Sensitivity
- Regulatory Impact
- Automation Level
- Reversibility
- Blast Radius

## Run Locally
```
pip install -r requirements.txt
python app.py
```

## Tech Stack
Python, Gradio

## Author
Built as part of a Forward Deployed Engineer portfolio series on AI governance.
