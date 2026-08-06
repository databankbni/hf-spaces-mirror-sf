# ==============================================================================
# preprocess.py - Tiền xử lý ảnh tín hiệu trước khi đưa vào model
# ==============================================================================
# Pipeline tiền xử lý CHÍNH XÁC như eval_tf trong notebook:
#   1. Resize về IMAGE_SIZE x IMAGE_SIZE (224x224)
#   2. Convert sang RGB (đề phòng ảnh grayscale hoặc RGBA)
#   3. ToTensor() - chuyển [0,255] → [0,1] float tensor
#   4. Normalize((0.5, 0.5, 0.5), (0.5, 0.5, 0.5)) - chuyển về [-1, 1]
#   5. Thêm batch dimension
# ==============================================================================

import torch
from torchvision import transforms
from PIL import Image

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import IMAGE_SIZE


def get_eval_transform():
    """
    Tạo transform pipeline cho inference.
    Đúng như eval_tf trong notebook train model.
    KHÔNG có data augmentation (RandomAffine, RandomErasing).
    """
    return transforms.Compose([
        transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),
        transforms.ToTensor(),
        transforms.Normalize((0.5, 0.5, 0.5), (0.5, 0.5, 0.5)),
    ])


# Cache transform pipeline ở module level (tạo 1 lần duy nhất khi import)
_eval_transform = get_eval_transform()


def preprocess_sample(sample_path, device):
    """
    Tiền xử lý 1 ảnh tín hiệu để đưa vào model.
    
    Args:
        sample_path (str): Đường dẫn tới file ảnh
        device (str hoặc torch.device): Device để đưa tensor lên (cpu/cuda)
    
    Returns:
        torch.Tensor: Tensor shape (1, 3, 224, 224), đã normalize, trên đúng device
    
    Raises:
        FileNotFoundError: Nếu file ảnh không tồn tại
        Exception: Nếu không đọc được ảnh
    """
    # Kiểm tra file tồn tại
    if not os.path.exists(sample_path):
        raise FileNotFoundError(f"Không tìm thấy file: {sample_path}")

    # Đọc ảnh và chuyển sang RGB
    image = Image.open(sample_path).convert("RGB")

    # Áp dụng transform (resize + totensor + normalize)
    # Áp dụng transform (resize + totensor + normalize) — dùng bản cache
    input_tensor = _eval_transform(image)

    # Thêm batch dimension: (3, 224, 224) → (1, 3, 224, 224)
    input_tensor = input_tensor.unsqueeze(0)

    # Đưa tensor lên đúng device
    input_tensor = input_tensor.to(device)

    return input_tensor
