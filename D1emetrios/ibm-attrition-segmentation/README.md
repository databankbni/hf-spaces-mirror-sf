---
title: IBM HR Attrition Segmentation
emoji: 📊
colorFrom: blue
colorTo: green
sdk: gradio
sdk_version: 6.21.0
app_file: app.py
pinned: false
license: mit
---

# IBM HR Attrition — Employee Segmentation & Retention Intelligence

An interactive K-Means clustering application built for IBM's HR Analytics division
(prepared for CHRO Dr. Sarah Chen). It discovers natural employee segments from 1,470
employee records and characterises each segment by its demographic, job, seniority,
satisfaction and **attrition** profile — turning a reactive *"who left?"* question into
a proactive *"what kinds of employees are at risk?"* strategy.

## Features
- **Overview & KPIs** — attrition rate and workforce composition by segment.
- **Model evaluation** — Elbow Method and Silhouette Score for k = 2…10, with the
  chosen k justified.
- **Segment profiles** — plain-language descriptions, comparison heatmap, business labels.
- **Scenario simulator** — assign a hypothetical employee to the closest segment and
  see that segment's attrition rate.

## Method
Nominal variables one-hot encoded; ordinal variables treated as ordered integers and
standardized; continuous variables standardized with `StandardScaler`. Attrition is
excluded from the features and used only to profile segments. Model:
`KMeans(n_clusters=4, n_init=10, random_state=42)`.

## Run locally
```bash
pip install -r requirements.txt
python app.py
```
`IBM_Dataset.csv` must be in the working directory.
