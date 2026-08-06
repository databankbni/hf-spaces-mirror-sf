#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────
# 黃金 Playbook 偵察器 — 一鍵重啟腳本
# 用法:  bash /home/gold-playbook-scanner/start.sh
# 做嘅嘢: 1) 殺死舊 Flask + cloudflared
#         2) 重起 Flask (python3, port 8077)
#         3) 重起 cloudflared tunnel
#         4) 抽返新公開 URL 印出嚟
# ─────────────────────────────────────────────────────────────
set -u
PROJ=/home/gold-playbook-scanner
BACKEND=$PROJ/backend
PORT=8077
CF=/tmp/cloudflared
LOG_FLASK=/tmp/gold_flask.log
LOG_CF=/tmp/gold_cf.log

echo "▸ 殺死舊 process…"
# 呢個沙盒環境冇 pkill/pgrep,用 /proc 掃 cmdline 自己搵 PID 殺
for pid in /proc/[0-9]*; do
  p=${pid#/proc/}
  cmd=$(tr '\0' ' ' < "$pid/cmdline" 2>/dev/null)
  case "$cmd" in
    *server.py*|*"cloudflared tunnel"*) kill "$p" 2>/dev/null && echo "  殺咗 PID $p" ;;
  esac
done
sleep 2

echo "▸ 起 Flask (port $PORT)…"
cd "$BACKEND" || { echo "✗ 搵唔到 $BACKEND"; exit 1; }
nohup python3 server.py > "$LOG_FLASK" 2>&1 &
FLASK_PID=$!
sleep 4

# 健康檢查
if curl -s "http://localhost:$PORT/" >/dev/null 2>&1; then
  echo "  ✓ Flask 起咗 (PID $FLASK_PID)"
else
  echo "  ✗ Flask 未起到,睇 log: $LOG_FLASK"; tail -n 20 "$LOG_FLASK"; exit 1
fi

echo "▸ 起 cloudflared tunnel…"
nohup "$CF" tunnel --url "http://localhost:$PORT" --no-autoupdate > "$LOG_CF" 2>&1 &
CF_PID=$!

echo "▸ 等 tunnel URL (最多 30 秒)…"
URL=""
for i in $(seq 1 30); do
  URL=$(grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' "$LOG_CF" 2>/dev/null | head -n1)
  [ -n "$URL" ] && break
  sleep 1
done

echo ""
echo "═══════════════════════════════════════════"
if [ -n "$URL" ]; then
  echo "  ✓ 搞掂!  公開 URL:"
  echo "    $URL"
else
  echo "  ⚠ tunnel 未抽到 URL,睇 log: $LOG_CF"
  tail -n 15 "$LOG_CF"
fi
echo "  Flask PID: $FLASK_PID  ·  cloudflared PID: $CF_PID"
echo "  Flask log: $LOG_FLASK"
echo "  CF log:    $LOG_CF"
echo "═══════════════════════════════════════════"


