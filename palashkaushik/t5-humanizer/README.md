---
title: T5 Humanizer API
emoji: 🎭
colorFrom: indigo
colorTo: purple
sdk: docker
app_port: 7860
suggested_hardware: t4-small
suggested_storage: small
---

# T5 Humanizer API

API endpoint for AI text humanization using a fine-tuned T5 model.

**Endpoint:** `POST /humanize`
**Input:** `{"text": "AI-generated text here..."}`
**Output:** `{"humanized": "...", "original_length": 123, "humanized_length": 145, "engine": "t5"}`

## Pipeline

```
strip_ai_tells -> T5 model -> strip_ai_tells -> burstiness -> voice -> structure -> post_process
```

Trained on 6,234 steps with curated humanization pairs.
