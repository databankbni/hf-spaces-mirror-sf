FROM mambaorg/micromamba:2.8-debian13-slim

COPY --chown=$MAMBA_USER:$MAMBA_USER environment.yml /tmp/environment.yml

RUN micromamba install -y -n base -f /tmp/environment.yml && \
    micromamba clean --all --yes

# Required by micromamba to activate the environment in subsequent RUN/CMD layers
ARG MAMBA_DOCKERFILE_ACTIVATE=1

WORKDIR /app
COPY --chown=$MAMBA_USER:$MAMBA_USER . .

EXPOSE 7860

CMD ["python", "app.py"]
