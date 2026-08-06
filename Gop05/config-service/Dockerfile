FROM python:3.11-slim
WORKDIR /app
RUN pip install fastapi uvicorn pyyaml
COPY . .
ENV APP_PORT=8318
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "7860"]