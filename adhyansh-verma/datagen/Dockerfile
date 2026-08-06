FROM python:3.9-slim

RUN useradd -m -u 1000 user
RUN mkdir -p /data && chown user:user /data

USER user
ENV PATH="/home/user/.local/bin:$PATH"
ENV DATA_DIR="/data"

WORKDIR /app

COPY --chown=user ./requirements.txt requirements.txt
RUN pip install --no-cache-dir --upgrade -r requirements.txt

COPY --chown=user . /app
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "7860"]
