# ==============================================================================
# inference.py - Load model và chạy inference
# ==============================================================================
# Hỗ trợ 2 cách load model:
#   1. TorchScript (.pt) - ưu tiên, đã trace sẵn, không cần class definition
#   2. State dict (.pth) - fallback, cần class RadarClassifierV5
# ==============================================================================

import torch
import torch.nn.functional as F
import os
import time

from utils.preprocess import preprocess_sample
from utils.model_definition import RadarClassifierV5


def load_ai_model(model_path, fallback_path, num_classes, device):
    """
    Load model AI từ file .pt hoặc .pth.
    
    Thứ tự ưu tiên:
        1. Load TorchScript từ .pt (nhanh, không cần class definition)
        2. Nếu lỗi → Load state_dict từ .pth (cần RadarClassifierV5 class)
        3. Nếu cả 2 đều lỗi → raise Exception
    
    Args:
        model_path (str): Đường dẫn file .pt (TorchScript)
        fallback_path (str): Đường dẫn file .pth (state_dict)
        num_classes (int): Số lượng class
        device (str): Device ("cpu" hoặc "cuda")
    
    Returns:
        model: Model đã load, ở chế độ eval()
        str: Loại model đã load ("torchscript" hoặc "state_dict")
    """
    # --- Thử load TorchScript (.pt) ---
    if os.path.exists(model_path):
        try:
            print(f"[INFO] Đang load TorchScript model từ: {model_path}")
            model = torch.jit.load(model_path, map_location=device)
            model.eval()
            print(f"[OK] Load TorchScript model thành công!")
            return model, "torchscript"
        except Exception as e:
            print(f"[WARN] Không load được TorchScript: {e}")
    else:
        print(f"[WARN] Không tìm thấy file: {model_path}")

    # --- Fallback: Load state_dict (.pth) ---
    if os.path.exists(fallback_path):
        try:
            print(f"[INFO] Đang load state_dict từ: {fallback_path}")
            model = RadarClassifierV5(num_classes)
            state_dict = torch.load(fallback_path, map_location=device, weights_only=True)
            model.load_state_dict(state_dict)
            model.to(device)
            model.eval()
            print(f"[OK] Load state_dict model thành công!")
            return model, "state_dict"
        except Exception as e:
            print(f"[ERROR] Không load được state_dict: {e}")
            raise
    else:
        print(f"[ERROR] Không tìm thấy file: {fallback_path}")

    raise FileNotFoundError(
        f"Không tìm thấy model nào!\n"
        f"  - TorchScript: {model_path}\n"
        f"  - State dict:  {fallback_path}\n"
        f"Hãy đặt file model vào thư mục model/"
    )


def predict_sample(model, sample_path, class_names, device):
    """
    Chạy inference trên 1 ảnh tín hiệu.
    
    Args:
        model: Model đã load (eval mode)
        sample_path (str): Đường dẫn tới file ảnh
        class_names (list): Danh sách tên class theo thứ tự index
        device (str): Device ("cpu" hoặc "cuda")
    
    Returns:
        tuple: (label, confidence, latency_ms)
            - label (str): Tên class dự đoán
            - confidence (float): Độ tin cậy (%)
            - latency_ms (int): Thời gian inference (ms)
    """
    # Đo thời gian total processing (bao gồm: đọc file + preprocess + model inference)
    start_time = time.time()

    # Tiền xử lý ảnh
    input_tensor = preprocess_sample(sample_path, device)

    # Chạy model inference (không tính gradient)
    with torch.no_grad():
        output = model(input_tensor)

    # Tính probability bằng softmax
    probabilities = F.softmax(output, dim=1)

    # Lấy index có probability cao nhất
    confidence_value, predicted_index = torch.max(probabilities, dim=1)

    # Chuyển sang Python scalar
    predicted_index = predicted_index.item()
    confidence = confidence_value.item() * 100  # Chuyển sang %

    # Lấy label từ class_names
    label = class_names[predicted_index]

    # Tính latency
    end_time = time.time()
    latency_ms = int((end_time - start_time) * 1000)

    return label, confidence, latency_ms
