---
title: Radar Telecom AI Signal Classifier
emoji: 🛰️
colorFrom: blue
colorTo: red
sdk: docker
pinned: false
license: mit
short_description: AI classifier for 12 Radar and Telecom signals
---

# 🛰️ Radar & Telecom AI Signal Classifier

Hệ thống phân loại **12 loại tín hiệu Radar & Viễn thông** sử dụng mô hình Deep Learning (ResNet-based CNN).

## Tính Năng

| Nhóm | Loại Tín Hiệu |
|------|--------------|
| 🔴 **Radar (4 loại)** | Barker · LFM · Rect · StepFM |
| 🟢 **Viễn thông (8 loại)** | 16-QAM · B-FM · BPSK · CPFSK · DSB-AM · GFSK · PAM4 · QPSK |

## Web UI

Truy cập giao diện Gradio tại: **`/`** (Root URL)

- Chọn loại tín hiệu từ dropdown
- Nhấn "Classify Random Sample"
- Xem kết quả phân loại + ảnh tín hiệu + confidence score

## REST API (cho ESP32)

Server cung cấp REST API tương thích ngược hoàn toàn với firmware ESP32:

### `GET /health`
```json
{
  "status": "ok",
  "model_loaded": true,
  "num_classes": 12,
  "platform": "huggingface-spaces"
}
```

### `POST /predict_random`
```json
// Request body:
{ "signal_type": "BPSK", "count": 1 }

// Response:
{
  "status": "success",
  "label": "BPSK",
  "confidence": 98.45,
  "latency_ms": 23,
  "chosen_file": "BPSK_0001.jpg",
  "image_url": "/archive/BPSK/BPSK_0001.jpg"
}
```

### `GET /list_samples`
```json
{
  "status": "ok",
  "total_images": 1200,
  "archive": { "BPSK": 100, "LFM": 100, ... }
}
```

## ESP32 Configuration

Cập nhật firmware ESP32 để kết nối tới HF Space:

```cpp
// esp32_client.ino
String serverBaseUrl = "https://anthonydong-radar-telecom-ai.hf.space";

// Dùng WiFiClientSecure với setInsecure() cho HTTPS
WiFiClientSecure client;
client.setInsecure();
HTTPClient http;
http.begin(client, url);
```

## Kiến Trúc

```
FastAPI (port 7860)
├── GET  /health           → Server status
├── POST /predict_random   → AI inference
├── GET  /list_samples     → Archive info
├── GET  /archive/...      → Image files
└── GET  /                 → Gradio Web UI
```

## Thông Tin Kỹ Thuật

- **Framework**: FastAPI + Gradio (trên HF Spaces)
- **Model**: RadarClassifierV5 (ResNet-based CNN, ~98K params)
- **Input**: Ảnh spectrogram/signal image (224×224)
- **Output**: Label + Confidence + Latency
- **Device**: CPU (HF Spaces free tier)

## Nhóm Phát Triển

**Nhóm 12** — Đồ án Phân loại tín hiệu Radar & Viễn thông sử dụng Deep Learning
