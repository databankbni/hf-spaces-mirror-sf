---
title: EU-Halt
emoji: 🔍
colorFrom: blue
colorTo: red
sdk: gradio
sdk_version: "5.12.0"
app_file: app.py
pinned: false
license: apache-2.0
---

# EU-Halt — per-token epistemic uncertainty for frozen LLMs

Paste any text, see which tokens the model is uncertain about.

- One extra forward pass (no LLM fine-tuning).
- K=4 lightweight heads, trained by KL self-distillation.
- Pairwise JSD → uncertainty score.
- Tested across Qwen3, Llama-3.2, Phi-3.5, Gemma-2 families.
