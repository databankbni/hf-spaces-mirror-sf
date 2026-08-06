# ==============================================================================
# config.py - Cau hinh chung cho AI Signal Server
# ==============================================================================
# File nay chua tat ca cac tham so co the chinh sua de dang.
# Dam bao CLASS_NAMES dung thu tu alphabetical nhu ImageFolder da train.
#
# Tuong thich:
#   - Local Flask/FastAPI server
#   - Hugging Face Spaces (FastAPI + Gradio tren port 7860)
# ==============================================================================

import os

# --- Đường dẫn Model ---
# Ưu tiên load file .pt (TorchScript) trước, nếu lỗi thì fallback sang .pth (state_dict)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "model", "trained_model.pt")
FALLBACK_MODEL_PATH = os.path.join(BASE_DIR, "model", "best.pth")

# --- Thư mục chứa ảnh mẫu ---
SAMPLES_DIR = os.path.join(BASE_DIR, "samples")

# --- Thư mục archive chứa ~6400 ảnh mỗi loại tín hiệu ---
ARCHIVE_DIR = os.path.join(SAMPLES_DIR, "archive")

# --- Kích thước ảnh đầu vào ---
IMAGE_SIZE = 224

# --- Device ---
# "cpu" cho máy không có GPU, "cuda" nếu có GPU NVIDIA
DEVICE = "cpu"

# --- Danh sách class ---
# THỨ TỰ PHẢI ĐÚNG theo alphabetical sort của ImageFolder khi train.
# Nếu sai thứ tự, model sẽ dự đoán đúng index nhưng label hiển thị sẽ SAI.
# Đã trích xuất từ dataset Kaggle: radarcommunsignaldata2026train
CLASS_NAMES = [
    "16-QAM",   # Index 0
    "B-FM",     # Index 1
    "BPSK",     # Index 2
    "Barker",   # Index 3
    "CPFSK",    # Index 4
    "DSB-AM",   # Index 5
    "GFSK",     # Index 6
    "LFM",      # Index 7
    "PAM4",     # Index 8
    "QPSK",     # Index 9
    "Rect",     # Index 10
    "StepFM",   # Index 11
]

# --- Số class ---
NUM_CLASSES = len(CLASS_NAMES)

# --- Server ---
# Port: Doc tu bien moi truong PORT (HF Spaces set tu dong)
# Mac dinh 7860 cho HF Spaces, 5000 cho local
SERVER_HOST = "0.0.0.0"
SERVER_PORT = int(os.environ.get("PORT", 7860))
SERVER_DEBUG = False

# --- API Key (Bảo mật endpoint) ---
# Đọc từ biến môi trường API_KEY. Nếu không có, dùng key mặc định.
# QUAN TRỌNG: Trên production (HF Spaces), set secret qua Settings > Secrets.
API_KEY = os.environ.get("API_KEY", "DGL23161292")

# --- Dinh dang file anh ho tro ---
SUPPORTED_EXTENSIONS = [".jpg", ".jpeg", ".png", ".bmp", ".tiff"]
