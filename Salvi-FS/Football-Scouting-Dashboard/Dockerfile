FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc g++ libffi-dev && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENV PYTHONPATH="/app/src/core/som:/app/src/core/data_scouting:/app/src/web:${PYTHONPATH}"

# Criar utilizador não-root (requisito HF) e dar-lhe permissões de escrita
RUN useradd -m -u 1000 user && \
    chown -R user:user /app

USER user
ENV HOME=/home/user

WORKDIR /app

EXPOSE 7860

CMD ["python", "src/web/main.py"]
