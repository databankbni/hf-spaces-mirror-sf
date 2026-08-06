FROM ollama/ollama:latest

ENV OLLAMA_MODELS="/tmp/.ollama/models"
ENV OLLAMA_ORIGINS="*"
ENV OLLAMA_HOST="0.0.0.0:7860"
ENV OLLAMA_NUM_PARALLEL="1"
ENV OLLAMA_MAX_LOADED_MODELS="1"

EXPOSE 7860

RUN mkdir -p /tmp/.ollama/models && chmod -R 777 /tmp && \
    ollama serve & \
    until ollama list >/dev/null 2>&1; do sleep 1; done && \
    ollama pull gemma4:12b && \
    pkill ollama

ENTRYPOINT ["ollama", "serve"]

