# ==============================================================================
# app.py - FastAPI + Gradio AI Signal Server (Hugging Face Spaces)
# ==============================================================================
# Architecture:
#   - FastAPI: REST API for ESP32 and Browser
#     Endpoints: /health, /predict_random, /list_samples, /archive/...
#   - Gradio: Web UI demo, mounted at /
#   - Both run on port 7860 (required by HF Spaces - publicly exposed via HTTPS)
#
# ESP32 endpoint: POST https://anthonydong-radar-telecom-ai.hf.space/predict_random
# Web UI:         https://anthonydong-radar-telecom-ai.hf.space/
# ==============================================================================

import os
import sys
import random

# Fix encoding for Windows console
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

from fastapi import FastAPI, Request, Depends, Header, HTTPException
from fastapi.responses import JSONResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
import gradio as gr

# Add current directory to path for config import
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import (
    MODEL_PATH,
    FALLBACK_MODEL_PATH,
    ARCHIVE_DIR,
    CLASS_NAMES,
    NUM_CLASSES,
    DEVICE,
    SUPPORTED_EXTENSIONS,
    API_KEY,
)
from utils.inference import load_ai_model, predict_sample

# ==============================================================================
# Load model ONCE at server startup
# ==============================================================================
print("=" * 60)
print("  RADAR AND TELECOM AI - HF SPACES SERVER")
print("=" * 60)
print(f"  Device:      {DEVICE}")
print(f"  Classes:     {NUM_CLASSES}")
print(f"  Model:       {MODEL_PATH}")
print(f"  Fallback:    {FALLBACK_MODEL_PATH}")
print(f"  Archive dir: {ARCHIVE_DIR}")
print("=" * 60)

try:
    model, model_type = load_ai_model(
        MODEL_PATH, FALLBACK_MODEL_PATH, NUM_CLASSES, DEVICE
    )
    print(f"[OK] Model loaded ({model_type}). Server ready!")
except Exception as e:
    print(f"[CRITICAL] Cannot load model: {e}")
    model = None
    model_type = None

print("=" * 60)

# ==============================================================================
# RAM Cache — Quét thư mục archive 1 LẦN duy nhất lúc khởi động
# Tránh os.listdir() lặp lại trên mỗi request (I/O Disk bottleneck).
# Gradio UI cũng dùng cache này thay vì quét lại.
# ==============================================================================
print("[INFO] Building archive file cache...")
ARCHIVE_FILES: dict[str, list[str]] = {}
for _class_name in CLASS_NAMES:
    _class_dir = os.path.join(ARCHIVE_DIR, _class_name)
    if os.path.isdir(_class_dir):
        ARCHIVE_FILES[_class_name] = [
            f for f in os.listdir(_class_dir)
            if os.path.splitext(f)[1].lower() in SUPPORTED_EXTENSIONS
        ]
        print(f"  [Cache] {_class_name}: {len(ARCHIVE_FILES[_class_name])} images")
    else:
        ARCHIVE_FILES[_class_name] = []
        print(f"  [WARN]  {_class_name}: directory not found")
print("=" * 60)

# ==============================================================================
# Initialize FastAPI App
# ==============================================================================
fastapi_app = FastAPI(
    title="Radar Telecom AI Classifier",
    description="REST API to classify 12 signal types (Radar and Telecom) using Deep Learning",
    version="2.0.0",
)

# CORS middleware - allow ESP32 and all browsers to call API
fastapi_app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==============================================================================
# Security — API Key Dependency
# Áp dụng lên các endpoint cần bảo vệ bằng Depends(verify_api_key).
# /health là PUBLIC để ESP32 lấy class_names mà không cần key.
# ==============================================================================
async def verify_api_key(x_api_key: str = Header(default=None)):
    """
    FastAPI Dependency: Kiểm tra header 'X-API-Key'.
    Trả về 401 Unauthorized nếu key thiếu hoặc sai.
    """
    if x_api_key != API_KEY:
        raise HTTPException(
            status_code=401,
            detail={
                "status": "error",
                "message": "Unauthorized: API Key không hợp lệ hoặc bị thiếu. "
                           "Thêm header 'X-API-Key: <key>' vào request.",
            },
        )
    return x_api_key


# ==============================================================================
# Helper — Chạy inference trên 1 ảnh (DRY, tránh lặp code)
# ==============================================================================
def _run_inference(signal_type: str, filename: str) -> dict:
    """
    Chạy inference cho 1 file ảnh trong archive.

    Returns:
        dict kết quả hoặc dict lỗi.
    """
    sample_path = os.path.join(ARCHIVE_DIR, signal_type, filename)
    try:
        label, confidence, latency_ms = predict_sample(
            model, sample_path, CLASS_NAMES, DEVICE
        )
        return {
            "chosen_file": filename,
            "label": label,
            "confidence": round(confidence, 2),
            "latency_ms": latency_ms,
            "image_url": f"/archive/{signal_type}/{filename}",
        }
    except Exception as e:
        return {
            "chosen_file": filename,
            "status": "error",
            "message": str(e),
        }


# ==============================================================================
# Endpoint: Health Check
# ==============================================================================
@fastapi_app.get("/health")
async def health_check():
    """
    GET /health
    Kiểm tra server và model. PUBLIC endpoint — không yêu cầu API Key.
    ESP32 dùng endpoint này để lấy class_names động lúc setup().
    """
    return JSONResponse({
        "status": "ok",
        "message": "AI Signal Server is running on Hugging Face Spaces",
        "model_loaded": model is not None,
        "model_type": model_type,
        "device": DEVICE,
        "num_classes": NUM_CLASSES,
        "class_names": CLASS_NAMES,
        "platform": "huggingface-spaces",
    })


# ==============================================================================
# Endpoint: Predict Random (pick random from archive)
# ==============================================================================
@fastapi_app.post("/predict_random")
async def predict_random_endpoint(
    request: Request,
    _key: str = Depends(verify_api_key),
):
    """
    POST /predict_random
    Body JSON: {"signal_type": "QPSK", "count": 1}
    Header:    X-API-Key: <key>

    Chọn ngẫu nhiên ảnh từ RAM cache, chạy inference.
    Trả JSON phẳng khi count=1 (để tương thích ngược ESP32).
    """
    if model is None:
        return JSONResponse(
            {"status": "error", "message": "Model not loaded. Check model file."},
            status_code=500,
        )

    try:
        data = await request.json()
    except Exception:
        return JSONResponse(
            {"status": "error", "message": "Request must be JSON with Content-Type: application/json"},
            status_code=400,
        )

    signal_type = data.get("signal_type", None)
    count = data.get("count", 1)

    if not signal_type:
        return JSONResponse(
            {"status": "error", "message": "Missing field signal_type in JSON body"},
            status_code=400,
        )

    if signal_type not in CLASS_NAMES:
        return JSONResponse(
            {
                "status": "error",
                "message": f"Invalid signal_type: {signal_type}",
                "valid_types": CLASS_NAMES,
            },
            status_code=400,
        )

    try:
        count = max(1, min(10, int(count)))
    except (ValueError, TypeError):
        count = 1

    # Lấy danh sách file từ RAM Cache (không cần os.listdir)
    image_files = ARCHIVE_FILES.get(signal_type, [])
    if not image_files:
        return JSONResponse(
            {"status": "error", "message": f"No images in archive/{signal_type}/"},
            status_code=404,
        )

    if count == 1:
        # JSON phẳng — tương thích ngược với ESP32
        chosen_filename = random.choice(image_files)
        result = _run_inference(signal_type, chosen_filename)
        if "status" in result and result["status"] == "error":
            return JSONResponse(
                {"status": "error", "message": result.get("message", "Inference error")},
                status_code=500,
            )
        return JSONResponse({"status": "success", "signal_type": signal_type, **result})
    else:
        chosen_filenames = (
            random.sample(image_files, count)
            if count <= len(image_files)
            else [random.choice(image_files) for _ in range(count)]
        )
        results = [_run_inference(signal_type, fn) for fn in chosen_filenames]
        return JSONResponse({
            "status": "success",
            "signal_type": signal_type,
            "results": results,
        })


# ==============================================================================
# Endpoint: List Samples
# ==============================================================================
@fastapi_app.get("/list_samples")
async def list_samples(_key: str = Depends(verify_api_key)):
    """GET /list_samples
    Header: X-API-Key: <key>
    Liệt kê số ảnh trong archive cho từng loại tín hiệu (từ RAM cache).
    """
    archive_info = {class_name: len(files) for class_name, files in ARCHIVE_FILES.items()}
    total_images = sum(archive_info.values())
    return JSONResponse({
        "status": "ok",
        "total_images": total_images,
        "archive": archive_info,
    })


# ==============================================================================
# Endpoint: Serve Archive Images
# ==============================================================================
@fastapi_app.get("/archive/{signal_type}/{filename}")
def serve_archive(signal_type: str, filename: str):
    """GET /archive/<signal_type>/<filename> - Serve image file from archive."""
    if signal_type not in CLASS_NAMES:
        return JSONResponse(
            {"status": "error", "message": "Invalid signal type"},
            status_code=400,
        )
    file_path = os.path.join(ARCHIVE_DIR, signal_type, filename)
    if not os.path.isfile(file_path):
        return JSONResponse(
            {"status": "error", "message": f"File not found: {filename}"},
            status_code=404,
        )
    return FileResponse(file_path)


# ==============================================================================
# Endpoint: Serve school logo
# ==============================================================================
@fastapi_app.get("/logo.png")
def serve_logo():
    """GET /logo.png - Serve school logo for the Gradio UI header."""
    logo_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logo.png")
    if os.path.isfile(logo_path):
        return FileResponse(logo_path, media_type="image/png")
    return JSONResponse({"error": "logo not found"}, status_code=404)


# ==============================================================================
# Gradio UI - Giao dien phan loai tin hieu
# ==============================================================================
RADAR_SIGNALS   = ["Barker", "LFM", "Rect", "StepFM"]
TELECOM_SIGNALS = ["16-QAM", "B-FM", "BPSK", "CPFSK", "DSB-AM", "GFSK", "PAM4", "QPSK"]


def gradio_predict(group: str, signal_type: str):
    """Phan loai 1 anh ngau nhien tu kho mau (dung RAM cache)."""
    if model is None:
        return None, "Model chưa được tải. Vui lòng thử lại sau.", ""

    # Lấy từ RAM cache thay vì os.listdir
    image_files = ARCHIVE_FILES.get(signal_type, [])
    if not image_files:
        return None, f"Không có ảnh mẫu trong: {signal_type}", ""

    chosen_filename = random.choice(image_files)
    sample_path = os.path.join(ARCHIVE_DIR, signal_type, chosen_filename)

    try:
        label, confidence, latency_ms = predict_sample(model, sample_path, CLASS_NAMES, DEVICE)
        detected_group = "Radar" if label in RADAR_SIGNALS else "Viễn thông"
        filled = int(confidence / 10)
        bar = "█" * filled + "░" * (10 - filled)
        result_text = (
            f"Nhóm tín hiệu :  {detected_group}\n"
            f"Loại tín hiệu :  {label}\n"
            f"Độ chính xác  :  {confidence:.1f}%\n"
            f"               [{bar}]\n"
            f"Thời gian     :  {latency_ms} ms\n"
            f"File mẫu      :  {chosen_filename}"
        )
        return sample_path, result_text, f"{label}  -  {confidence:.1f}%"
    except Exception as e:
        return None, f"Lỗi: {str(e)}", ""


def update_signal_choices(group: str):
    """Cap nhat danh sach tin hieu khi doi nhom."""
    choices = RADAR_SIGNALS if group == "Radar" else TELECOM_SIGNALS
    return gr.update(choices=choices, value=choices[0])


# --------------------------------------------------------------------------
# CSS
# --------------------------------------------------------------------------
UI_CSS = """
.app-header {
    display: flex;
    align-items: center;
    gap: 16px;
    padding: 14px 18px 12px 18px;
    background: #f4f7fb;
    border-bottom: 3px solid #003087;
    border-radius: 8px 8px 0 0;
    margin-bottom: 4px;
}
.app-header img { height: 68px; width: auto; object-fit: contain; }
.app-header-text { display: flex; flex-direction: column; gap: 4px; }
.school-name {
    font-size: 1.05rem; font-weight: 700;
    color: #003087; margin: 0; line-height: 1.3;
}
.system-name {
    font-size: 0.9rem; font-weight: 600;
    color: #b22222; margin: 0;
}
.system-info { font-size: 0.78rem; color: #777; margin: 0; }
#btn-classify { min-height: 42px; font-size: 1rem; font-weight: 600; }
#out-text textarea {
    font-family: 'Courier New', monospace;
    font-size: 0.92rem; line-height: 1.75; background: #f5f8ff;
}
"""

# --------------------------------------------------------------------------
# Xay dung giao dien
# --------------------------------------------------------------------------
with gr.Blocks(css=UI_CSS, title="Phân loại Tín hiệu Radar & Viễn thông") as gradio_demo:

    # Header: logo + ten truong + ten he thong
    gr.HTML("""
        <div class="app-header">
            <img src="/logo.png" alt="Logo truong"
                 onerror="this.style.display='none'">
            <div class="app-header-text">
                <p class="school-name">&#272;&#7841;i h&#7885;c C&ocirc;ng ngh&#7879; K&#7929; thu&#7853;t TP.HCM</p>
                <p class="system-name">Ph&acirc;n lo&#7841;i T&iacute;n hi&#7879;u Radar &amp; Vi&#7877;n th&ocirc;ng</p>
                <p class="system-info">&#272;&#7891; &aacute;n m&ocirc;n h&#7885;c &nbsp;&middot;&nbsp; Đồng Gia Lượng - 23161292 &nbsp;&middot;&nbsp; RadarClassifierV5 (~102K tham s&#7889;)</p>
            </div>
        </div>
    """)

    with gr.Row():

        # Cot trai: dieu khien + ket qua
        with gr.Column(scale=1, min_width=270):

            group_radio = gr.Radio(
                choices=["Radar", "Viễn thông"],
                value="Radar",
                label="Nhóm tín hiệu",
                info="Chọn nhóm để lọc danh sách loại tín hiệu",
            )

            signal_dropdown = gr.Dropdown(
                choices=RADAR_SIGNALS,
                value=RADAR_SIGNALS[0],
                label="Loại tín hiệu",
                info="Một ảnh mẫu ngẫu nhiên sẽ được lấy từ kho dữ liệu",
            )

            classify_btn = gr.Button(
                "Phân loại ngẫu nhiên",
                variant="primary",
                elem_id="btn-classify",
            )

            gr.HTML("<hr style='border:none;border-top:1px solid #e0e6f0;margin:8px 0;'>")

            out_text = gr.Textbox(
                label="Kết quả phân loại",
                lines=7,
                interactive=False,
                placeholder="Nhấn Phân loại để bắt đầu...",
                elem_id="out-text",
            )

            out_label = gr.Textbox(
                label="Kết luận",
                interactive=False,
                placeholder="—",
            )

        # Cot phai: anh tin hieu
        with gr.Column(scale=1, min_width=280):
            out_img = gr.Image(
                label="Ảnh tín hiệu (chọn ngẫu nhiên từ kho)",
                height=340,
                show_download_button=False,
                interactive=False,
            )

    gr.HTML("""
        <div style="text-align:center;font-size:0.78rem;color:#aaa;
                    margin-top:10px;padding-top:8px;border-top:1px solid #eee;">
            REST API cho ESP32:
            <code>POST /predict_random</code> &nbsp;&middot;&nbsp;
            <code>GET /health</code> &nbsp;&middot;&nbsp;
            <code>GET /list_samples</code>
            &nbsp;&nbsp;|&nbsp;&nbsp; Port <b>7860</b>
        </div>
    """)

    # Su kien
    group_radio.change(
        fn=update_signal_choices,
        inputs=[group_radio],
        outputs=[signal_dropdown],
    )

    classify_btn.click(
        fn=gradio_predict,
        inputs=[group_radio, signal_dropdown],
        outputs=[out_img, out_text, out_label],
    )


# ==============================================================================
# Mount Gradio tren FastAPI
#
# Ly do dung path="" (chuoi rong) thay vi path="/":
#   - path="/"  -> Starlette strip "/" -> Gradio nhan "" -> redirect "/" -> "//
#                  -> 307 Temporary Redirect -> blank page tren HF Spaces
#   - path=""   -> Starlette khong strip gi -> Gradio nhan "/" truc tiep
#                  -> 200 OK HTML -> UI hien thi dung
#
# allowed_paths: cho phep Gradio serve anh tu thu muc archive (output_img)
# ==============================================================================
app = gr.mount_gradio_app(
    fastapi_app,
    gradio_demo,
    path="",
    allowed_paths=[ARCHIVE_DIR] if ARCHIVE_DIR and os.path.isdir(ARCHIVE_DIR) else None,
)


# ==============================================================================
# Entry Point
# ==============================================================================
if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", 7860))
    print(f"\nStarting AI Signal Server (HF Spaces mode)")
    print(f"  REST API:  http://0.0.0.0:{port}/health")
    print(f"  Gradio UI: http://0.0.0.0:{port}/")
    print(f"  Predict:   POST http://0.0.0.0:{port}/predict_random\n")

    uvicorn.run(
        "app:app",
        host="0.0.0.0",
        port=port,
        log_level="info",
    )
