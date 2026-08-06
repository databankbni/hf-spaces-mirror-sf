# Read the doc: https://huggingface.co/docs/hub/spaces-sdks-docker
# you will also find guides on how best to write your Dockerfile

FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

# 安装 Python 3.12 及创建虚拟环境所需的工具
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3.12 \
    python3.12-venv \
    python-is-python3 \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# 创建非 root 用户
RUN useradd -m -u 1001 user
USER user

WORKDIR /app

# 创建并激活虚拟环境（避免 Ubuntu 24.04 系统 pip 限制）
RUN python3 -m venv /home/user/venv
ENV PATH="/home/user/venv/bin:$PATH"

# 先复制依赖文件并安装，利用 Docker 缓存层
COPY --chown=user ./requirements.txt requirements.txt
RUN pip install --no-cache-dir --upgrade -r requirements.txt

# 复制项目代码
COPY --chown=user . /app

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "7860"]
