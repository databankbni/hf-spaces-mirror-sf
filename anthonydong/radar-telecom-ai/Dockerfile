FROM python:3.10-slim

WORKDIR /app

# Copy requirements trước để tận dụng Docker layer cache
COPY requirements.txt .

# Cài torch CPU-only từ PyTorch index (tránh kéo bản CUDA ~2GB)
RUN pip install --no-cache-dir \
    --extra-index-url https://download.pytorch.org/whl/cpu \
    -r requirements.txt

# Copy toàn bộ source code
COPY . .

# HF Spaces yêu cầu port 7860
EXPOSE 7860

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "7860"]

