# ── Imagen base: Python 3.11 slim ────────────────────────────────────────────
# Usamos slim para reducir tamaño. HuggingFace Spaces tiene ~16GB disponibles
# en CPU Basic, así que el modelo de embeddings carga sin problema.
FROM python:3.11-slim

# ── Variables de entorno ──────────────────────────────────────────────────────
# Evita que Python escriba .pyc y que el output quede en buffer
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Puerto que expone HuggingFace Spaces (siempre 7860)
ENV PORT=7860

# Evita prompts interactivos durante instalación de paquetes del sistema
ENV DEBIAN_FRONTEND=noninteractive

# ── Dependencias del sistema ──────────────────────────────────────────────────
# Necesarias para compilar algunas librerías Python (onnxruntime, pdfplumber, etc.)
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# ── Directorio de trabajo ─────────────────────────────────────────────────────
WORKDIR /app

# ── Instalar dependencias Python ──────────────────────────────────────────────
# Copiamos requirements primero para aprovechar cache de Docker:
# si no cambian las dependencias, este paso no se repite en rebuilds.
COPY requirements.txt .

# Instalamos sin cache para reducir tamaño de imagen
RUN pip install --no-cache-dir -r requirements.txt

# ── Copiar código fuente ──────────────────────────────────────────────────────
# Solo copiamos la carpeta app/ — los PDFs y ChromaDB local no son necesarios
# porque los embeddings ya están en Pinecone (nube)
COPY app/ ./app/

# ── Puerto expuesto ───────────────────────────────────────────────────────────
EXPOSE 7860

# ── Comando de arranque ───────────────────────────────────────────────────────
# HuggingFace Spaces requiere que la app escuche en 0.0.0.0:7860
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "7860"]
