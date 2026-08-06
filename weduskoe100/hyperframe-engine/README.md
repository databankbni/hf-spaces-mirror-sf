---
title: HyperFrame Engine
emoji: 🎬
colorFrom: indigo
colorTo: purple
sdk: docker
pinned: false
app_port: 7860
---

# 🎬 HyperFrame Render Service

Microservice asinkronus untuk merender animasi berbasis **Hyperframes** (HTML/CSS/JS) menjadi video **MP4 (H.264)**. Didesain khusus untuk di-deploy ke **Hugging Face Spaces**.

---

## 📋 Endpoint API

| Method | Endpoint | Deskripsi |
|--------|----------|-----------|
| `GET` | `/health` | Health check & statistik server |
| `POST` | `/api/render` | Buat job render baru |
| `GET` | `/api/status/:jobId` | Cek status & progress job |
| `GET` | `/api/download/:jobId` | Download hasil render (MP4) |
| `GET` | `/api/jobs` | Daftar semua job |
| `DELETE` | `/api/jobs/:jobId` | Hapus job tertentu |
| `POST` | `/api/cleanup` | Trigger cleanup file manual |
| `GET` | `/api-docs` | **Swagger UI** (interactive testing) |

---

## 🚀 Cara Menjalankan Secara Lokal

### Prerequisites
- Node.js >= 18
- Google Chrome / Chromium terinstall
- FFmpeg terinstall dan ada di PATH

### Install & Run

```bash
# Install dependencies
npm install

# Jalankan server
npm run dev
```

Server akan berjalan di `http://localhost:7860`.
Buka `http://localhost:7860/api-docs` untuk melihat dokumentasi API via Swagger UI.

---

## ⚙️ Arsitektur

Microservice ini menggunakan `@hyperframes/producer` di backend:
1. Menerima payload HTML.
2. Disimpan sementara sebagai `.html`.
3. Diproses oleh engine **Hyperframes** (memutar headless Chrome + FFmpeg).
4. Menghasilkan MP4 yang siap untuk diunduh.
5. Pembersihan otomatis dilakukan setiap 15 menit untuk menghemat kapasitas storage Hugging Face.
