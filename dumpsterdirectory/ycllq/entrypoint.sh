#!/bin/bash
set -e

echo "=== Container started at $(date) ==="

# 检查 /data 是否可写
if [ ! -w /data ]; then
    echo "ERROR: /data is not writable. Is the volume mounted correctly?"
    exit 1
fi

# 创建子目录和占位文件（确保存储桶 UI 显示文件夹）
mkdir -p /data/python /data/html

# 执行所有 .py 脚本（切换到 /data/python 运行，以支持相对路径）
if ls /data/python/*.py 1> /dev/null 2>&1; then
    echo "Running Python scripts in /data/python (excluding placeholder.py):"
    for pyfile in $(ls /data/python/*.py | sort); do
        if [[ "$pyfile" == */placeholder.py ]]; then
            echo "  - Skipping placeholder $pyfile"
            continue
        fi
        echo "  - Executing $pyfile ..."
        (cd /data/python && python "$pyfile")
    done
else
    echo "No .py files found in /data/python."
fi

# 加载 crontab（如果有）
if [ -f /data/crontab.txt ]; then
    echo "Loading crontab from /data/crontab.txt ..."
    crontab /data/crontab.txt
    service cron start
    echo "Cron service started."
else
    echo "No /data/crontab.txt found, cron not loaded."
fi

# 启动 HTTP 服务器（前台运行）
cd /data/html
echo "Starting HTTP server on port 7860, serving /data/html ..."
exec python -m http.server 7860 --directory /data/html