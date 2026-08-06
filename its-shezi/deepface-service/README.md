---
title: ViralClip DeepFace Service
emoji: 😊
colorFrom: red
colorTo: yellow
sdk: docker
app_port: 7860
pinned: false
---

# ViralClip DeepFace Service

Facial analysis (emotion, age, gender) for video frames using DeepFace.

## API

### `POST /analyze`

Detect and analyze faces in a base64-encoded video frame.

**Request body:**
```json
{
  "frame_b64": "<base64 jpeg>"
}
```

**Response:**
```json
{
  "faces": [
    {
      "face_index": 0,
      "emotion": {
        "dominant": "happy",
        "scores": {"happy": 0.82, "neutral": 0.12, "surprise": 0.04, "angry": 0.01, "sad": 0.01}
      },
      "age": 28,
      "gender": "Man",
      "gender_confidence": 0.94,
      "bbox": {"x": 120, "y": 45, "w": 80, "h": 90}
    }
  ],
  "face_count": 1,
  "dominant_emotion": "happy"
}
```

Returns `{"faces": [], "face_count": 0, "dominant_emotion": null}` when no faces are detected.

### `GET /health`

Returns `{"status": "ok"}`.
