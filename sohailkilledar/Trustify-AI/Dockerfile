FROM python:3.10-slim

WORKDIR /app

# Install system libraries for FAISS and OpenCV (Updated for Debian Trixie)
RUN apt-get update && apt-get install -y \
    libgomp1 \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY . .

RUN pip install --no-cache-dir -r requirements.txt

EXPOSE 7860

CMD ["python", "app.py"]