FROM python:3.10-slim

# 安装系统依赖（cron 是必需的，编译工具可选）
RUN apt-get update && apt-get install -y cron && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 复制 requirements.txt 并安装 Python 依赖（构建时完成）
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 复制启动脚本
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

EXPOSE 7860
ENTRYPOINT ["/entrypoint.sh"]