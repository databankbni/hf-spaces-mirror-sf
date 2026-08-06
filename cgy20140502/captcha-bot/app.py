# -*- coding: utf-8 -*-
import os
import sys
import json
import threading
import time
import datetime
import logging
import resource
import warnings
from collections import deque
import gradio as gr
from curl_cffi import requests as cffi_requests
from ppllocr import OCR

import spaces

# 在文件顶部添加
@spaces.GPU(duration=1)  # 假装用 GPU，实际不用
def dummy_gpu_func():
    pass

# ================= 配置常量 =================
CONFIG = {
    "LOG_MAX_LINES": 500,
    "LOG_RETENTION_HOURS": 24,
    "MEMORY_LIMIT_MB": 800,
    "AUTO_RESTART_ON_ERROR": True,
    "GRADIO_SHARE": False,
    "SERVER_PORT": int(os.environ.get("PORT", 7860)),
    "REQ_TIMEOUT": 10.0,      # 图片/提交等瞬时请求的超时时间
    "MAX_RETRIES": 2,         # 图片/提交请求重试次数
}

# ================= 全局状态管理 =================
class AppState:
    __slots__ = [
        "lock", "logs", "running", "paused", "start_time", 
        "waiting", "stats", "last_heartbeat", "error_count", 
        "max_consecutive_errors"
    ]
    
    def __init__(self):
        self.lock = threading.RLock()
        self.logs = deque(maxlen=CONFIG["LOG_MAX_LINES"])
        self.running = False
        self.paused = False
        self.start_time = None
        self.waiting = True
        self.stats = {
            "total_requests": 0,
            "success_count": 0,
            "fail_count": 0,
            "avg_latency_ms": 0.0,
            "last_error": None,
            "last_success_time": None,
        }
        self.last_heartbeat = time.time()
        self.error_count = 0
        self.max_consecutive_errors = 5

state = AppState()
ocr = OCR()

# ================= 会话管理 =================
def create_session():
    sess = cffi_requests.Session(
        impersonate="chrome120",
        allow_redirects=True,
        verify=True,
    )
    sess.headers.update({
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Accept-Encoding": "gzip, deflate, br",
        "Referer": "https://vjudge.net/",
        "Origin": "https://vjudge.net",
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-origin",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    })
    return sess

session = create_session()

# ================= 日志系统 =================
class LogEntry:
    __slots__ = ["ts", "msg", "level", "collapsed", "count", "metadata"]
    
    def __init__(self, msg, level="info", metadata=None):
        self.ts = datetime.datetime.now(datetime.timezone.utc).astimezone(
            datetime.timezone(datetime.timedelta(hours=8))
        ).strftime("%Y-%m-%d %H:%M:%S")
        self.msg = msg
        self.level = level
        self.collapsed = (level == "error")
        self.count = 1
        self.metadata = metadata or {}

def log(msg, level="info", metadata=None):
    entry = LogEntry(msg, level, metadata)
    with state.lock:
        if state.logs and not state.paused:
            last = state.logs[-1]
            if last.level == entry.level and last.msg == entry.msg:
                last.count += 1
                last.ts = entry.ts
                return
        state.logs.append(entry)
    
    print(f"[{entry.ts}] [{level.upper()}] {msg}", flush=True)
    
    if level == "error":
        state.error_count += 1
        state.stats["last_error"] = f"{entry.ts[11:]}: {msg}" 
    else:
        state.error_count = 0

# ================= 资源监控 =================
def monitor_resources():
    global session
    while True:
        try:
            mem_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
            # if mem_mb > CONFIG["MEMORY_LIMIT_MB"]:
            #     log(f"内存使用超限 ({mem_mb:.1f}MB)，清理旧日志", "info")
            #     with state.lock:
            #         cutoff = datetime.datetime.now() - datetime.timedelta(hours=CONFIG["LOG_RETENTION_HOURS"])
            #         state.logs = deque(
            #             [e for e in state.logs if datetime.datetime.strptime(e.ts, "%Y-%m-%d %H:%M:%S") > cutoff],
            #             maxlen=CONFIG["LOG_MAX_LINES"]
            #         )
        except Exception as e:
            log(f"资源监控异常: {str(e)[:50]}", "error")
        time.sleep(30)

# ================= 工具函数 =================
def get_utc8_time():
    return datetime.datetime.now(datetime.timezone.utc).astimezone(
        datetime.timezone(datetime.timedelta(hours=8))
    ).strftime("%Y-%m-%d %H:%M:%S")

def format_duration(seconds):
    if seconds is None: return "0s"
    h, remainder = divmod(int(seconds), 3600)
    m, s = divmod(remainder, 60)
    if h > 0: return f"{h}h {m}m {s}s"
    elif m > 0: return f"{m}m {s}s"
    return f"{s}s"

def format_number(num):
    if num >= 1000000: return f"{num/1000000:.1f}M"
    elif num >= 1000: return f"{num/1000:.1f}K"
    return str(num)

# ================= OCR 识别 =================
def ocr_fast(img_content, target_len=4):
    try:
        text, details = ocr.classification_box(img_content)
        if not details: return None
        sorted_chars = sorted(details, key=lambda x: x["box"][0])
        chars = [(d["char"], d["conf"]) for d in sorted_chars if d["char"].isalnum()]
        if not chars: return None
        if len(chars) > target_len:
            low_conf_idx = sorted(range(len(chars)), key=lambda i: chars[i][1])[:len(chars)-target_len]
            chars = [c for i, c in enumerate(chars) if i not in low_conf_idx]
        result = "".join(c[0] for c in chars[:target_len])
        if len(result) < target_len:
            result = result.ljust(target_len, "0")[:target_len]
        return result.upper() if result.isalnum() else None
    except Exception as e:
        log(f"OCR异常: {type(e).__name__}", "error")
        return None

# ================= 后台工作线程 =================
def worker():
    global session
    state.running = True
    state.start_time = time.time()
    log("Vjudge 自动机启动 (永久长连接/极速版)", "info")
    
    while state.running:
        if state.paused:
            time.sleep(1)
            continue
            
        try:
            state.waiting = True
            
            # 1. 长轮询获取任务 (timeout=None: 永不超时，死等服务器推送)
            try:
                resp = session.get(
                    "https://vjudge.net/util/luogu/captcha/next", 
                    timeout=None  # [核心] 彻底取消超时限制，一直挂起
                )
            except Exception as e:
                # 如果服务器熬不住主动断开了连接，或者网络闪断
                # 不视为错误，不刷日志，直接重新挂起即可
                time.sleep(1) 
                continue 
            
            # 检查 Cloudflare 拦截
            if resp.status_code == 403 or "Just a moment" in resp.text or "cloudflare" in resp.text.lower():
                log("检测到 Cloudflare 拦截，重建会话", "error")
                session = create_session()
                time.sleep(2)
                continue
                
            if not resp or not resp.text.strip():
                # 服务器返回了空数据，继续挂起
                continue
                
            tid = resp.text.strip()
            state.waiting = False
            log(f"获取任务: {tid}", "info", {"tid": tid})

            # [测速起点] 仅计算真实处理延迟，不包含长轮询干等时间
            process_start = time.time()

            # 2. 获取图片 (短超时，带重试)
            img_resp = None
            for attempt in range(CONFIG["MAX_RETRIES"]):
                try:
                    img_resp = session.get(f"https://vjudge.net/util/luogu/captcha/image?id={tid}", timeout=CONFIG["REQ_TIMEOUT"])
                    if img_resp and img_resp.status_code == 200:
                        break
                except Exception:
                    time.sleep(0.5)
            
            if not img_resp or img_resp.status_code != 200:
                status_code = img_resp.status_code if img_resp else "No Response"
                log(f"图片获取失败 [{status_code}]", "error")
                state.stats["fail_count"] += 1
                continue

            # 3. OCR 识别
            code = ocr_fast(img_resp.content)
            if not code or len(code) != 4:
                log("OCR识别异常，跳过提交", "error")
                state.stats["fail_count"] += 1
                continue

            # 4. 提交结果 (短超时，带重试)
            submit_resp = None
            for attempt in range(CONFIG["MAX_RETRIES"]):
                try:
                    submit_resp = session.post(
                        "https://vjudge.net/util/luogu/captcha/provide",
                        data={"id": tid, "code": code, "contributor": "cgy20140502"},
                        timeout=CONFIG["REQ_TIMEOUT"]
                    )
                    if submit_resp and submit_resp.status_code == 200:
                        break
                except Exception:
                    time.sleep(0.5)
            
            process_latency = (time.time() - process_start) * 1000
            success = submit_resp and submit_resp.status_code == 200
            
            if success:
                log(f"提交成功: {code} ({process_latency:.0f}ms)", "success", {"code": code, "latency_ms": process_latency})
                state.stats["success_count"] += 1
                state.stats["last_success_time"] = get_utc8_time()
            else:
                status_code = submit_resp.status_code if submit_resp else "No Response"
                log(f"提交失败 [{status_code}]", "error")
                state.stats["fail_count"] += 1

            # 更新滑动平均延迟
            if state.stats["success_count"] > 0:
                old_avg = state.stats["avg_latency_ms"]
                n = state.stats["success_count"]
                state.stats["avg_latency_ms"] = old_avg * (n-1)/n + process_latency/n

        except Exception as e:
            error_str = str(e)
            error_detail = error_str.split('\n')[0][:100]
            log(f"请求异常: {error_detail}", "error")
            state.stats["fail_count"] += 1
            
            # 只有在遇到严重网络错误（如连接重置、断网）时才重建 Session
            if any(kw in error_str.lower() for kw in ["connection", "reset", "eof", "403"]):
                log("检测到严重网络错误，重建会话以恢复", "info")
                session = create_session()
                time.sleep(2)
            else:
                time.sleep(1) # 防止未知错误导致死循环刷日志

# ================= UI 数据获取 =================
def get_uptime():
    if not state.start_time: return "0s"
    return format_duration(time.time() - state.start_time)

def get_status():
    if not state.running: return "未启动"
    if state.paused: return "已暂停"
    return "等待验证码" if state.waiting else "处理中"

def get_stats():
    with state.lock:
        s = state.stats
        total_attempts = s["success_count"] + s["fail_count"]
        success_rate = (s["success_count"] / total_attempts * 100) if total_attempts > 0 else 0
        return {
            "total": format_number(total_attempts),
            "success": format_number(s["success_count"]),
            "failed": format_number(s["fail_count"]),
            "rate": f"{success_rate:.1f}%",
            "avg_latency": f"{s['avg_latency_ms']:.0f}ms",
            "last_success": s["last_success_time"] or "暂无",
            "last_error": s["last_error"] or "暂无",
        }

def get_logs_html(filter_level=None, search_text=""):
    with state.lock: entries = list(state.logs)
    if filter_level and filter_level != "all": entries = [e for e in entries if e.level == filter_level]
    if search_text.strip():
        search_lower = search_text.lower()
        entries = [e for e in entries if search_lower in e.msg.lower()]
    
    lines = []
    html = """
    <div class="log-header">
        <div class="log-dot red"></div>
        <div class="log-dot yellow"></div>
        <div class="log-dot green"></div>
        <span class="log-title">System Logs</span>
    </div>
    <div class="log-content">
    """
    
    for entry in reversed(entries[-200:]):
        count_html = f'<span class="log-count">x{entry.count}</span>' if entry.count > 1 else ""
        safe_msg = entry.msg.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        
        lines.append(
            f'<div class="log-entry">'
            f'<span class="log-ts">{entry.ts[11:]}</span>'
            f'<span class="log-level {entry.level}">{entry.level}</span>'
            f'<span class="log-msg">{safe_msg}</span>'
            f'{count_html}'
            f'</div>'
        )
    
    html += "<br>".join(lines) if lines else '<div style="text-align:center;color:#4B5563;padding:40px;">暂无日志</div>'
    html += "</div>"
    return html

def init_and_update(filter_level=None, search_text=""):
    if not state.running: threading.Thread(target=worker, daemon=True).start()
    
    uptime = get_uptime()
    status = get_status()
    stats = get_stats()
    logs_html = get_logs_html(filter_level, search_text)
    
    status_class = {
        "未启动": "status-inactive", "已暂停": "status-paused", 
        "等待验证码": "status-waiting", "处理中": "status-working"
    }.get(status, "status-inactive")
    
    stats_html = f"""
    <div class="stats-grid">
        <div class="stat-card"><div class="stat-value">{stats['total']}</div><div class="stat-label">总请求</div></div>
        <div class="stat-card"><div class="stat-value stat-success">{stats['success']}</div><div class="stat-label">成功</div></div>
        <div class="stat-card"><div class="stat-value stat-error">{stats['failed']}</div><div class="stat-label">失败</div></div>
        <div class="stat-card"><div class="stat-value">{stats['rate']}</div><div class="stat-label">成功率</div></div>
        <div class="stat-card"><div class="stat-value">{stats['avg_latency']}</div><div class="stat-label">平均延迟</div></div>
        <div class="stat-card"><div class="stat-value">{uptime}</div><div class="stat-label">运行时长</div></div>
    </div>
    <div class="last-events">
        <div class="event-row">
            <span class="label">✅ 最后成功</span> 
            <span class="value">{stats['last_success']}</span>
        </div>
        <div class="event-row">
            <span class="label">❌ 最后错误</span> 
            <span class="value">{stats['last_error']}</span>
        </div>
    </div>
    """
    
    return (
        f"<span class='status-badge {status_class}'>{status}</span>",
        stats_html, logs_html,
        gr.update(value=filter_level), gr.update(value=search_text)
    )

def toggle_pause():
    with state.lock: state.paused = not state.paused
    action = "暂停" if state.paused else "恢复"
    log(f"用户操作: {action}服务", "info")
    return gr.update(value="继续运行" if state.paused else "暂停运行")

def reset_stats():
    with state.lock:
        state.stats = {
            "total_requests": 0, "success_count": 0, "fail_count": 0,
            "avg_latency_ms": 0.0, "last_error": None, "last_success_time": None,
        }
        state.error_count = 0
    log("统计信息已重置", "info")
    return init_and_update("all", "")[1]

def export_logs():
    with state.lock: entries = list(state.logs)
    lines = []
    for e in entries:
        lines.append(f"[{e.ts}] [{e.level.upper()}] {e.msg}" + (f" x{e.count}" if e.count > 1 else ""))
    return "\n".join(lines)

# ================= CSS 样式 =================
custom_css = """
:root {
    --bg-primary: #0B0F19;
    --bg-secondary: #111827;
    --bg-tertiary: #1F2937;
    --bg-card: rgba(30, 41, 59, 0.7);
    --border-color: rgba(255, 255, 255, 0.08);
    --border-hover: rgba(59, 130, 246, 0.5);
    --text-primary: #F9FAFB;
    --text-secondary: #9CA3AF;
    --text-muted: #6B7280;
    --accent-primary: #3B82F6;
    --accent-success: #10B981;
    --accent-error: #EF4444;
    --accent-warning: #F59E0B;
    --shadow-glow: 0 0 20px rgba(59, 130, 246, 0.15);
    --radius-md: 12px;
    --radius-lg: 16px;
    --transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
}
* { box-sizing: border-box; }
html, body {
    margin: 0 !important; padding: 0 !important;
    width: 100vw !important; height: 100vh !important;
    overflow: hidden !important;
    background: var(--bg-primary) !important;
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif !important;
    color: var(--text-primary);
}
body::before {
    content: ""; position: fixed; top: 0; left: 0; width: 100%; height: 100%;
    background: 
        radial-gradient(circle at 10% 20%, rgba(59, 130, 246, 0.05) 0%, transparent 40%),
        radial-gradient(circle at 90% 80%, rgba(16, 185, 129, 0.05) 0%, transparent 40%);
    pointer-events: none; z-index: 0;
}
.gradio-container {
    width: 100vw !important; height: 100vh !important; max-width: 100% !important;
    margin: 0 !important; padding: 20px !important;
    display: flex !important; flex-direction: column !important;
    overflow: hidden !important; gap: 16px !important;
    background: transparent !important; position: relative; z-index: 1;
}
footer { display: none !important; }
.gradio-container h1 {
    background: linear-gradient(135deg, #60A5FA 0%, #34D399 100%);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    font-weight: 800 !important; font-size: 28px !important; margin: 0 !important;
    text-align: center; flex-shrink: 0; letter-spacing: -0.5px;
    text-shadow: 0 4px 12px rgba(59, 130, 246, 0.2);
}
.header-section {
    display: flex; justify-content: space-between; align-items: center;
    padding: 14px 24px; background: var(--bg-card); backdrop-filter: blur(12px);
    border: 1px solid var(--border-color); border-radius: var(--radius-lg);
    box-shadow: 0 4px 24px rgba(0,0,0,0.2); flex-shrink: 0;
}
.status-badge { 
    padding: 8px 20px; border-radius: 24px; font-size: 13px; font-weight: 600; 
    letter-spacing: 0.5px; display: inline-flex; align-items: center; gap: 8px;
}
.status-badge::before {
    content: ""; width: 8px; height: 8px; border-radius: 50%; display: inline-block;
}
.status-inactive { background: rgba(107, 114, 128, 0.2); color: #9CA3AF; }
.status-inactive::before { background: #6B7280; }
.status-paused { background: rgba(245, 158, 11, 0.15); color: #FCD34D; border: 1px solid rgba(245, 158, 11, 0.3); }
.status-paused::before { background: #F59E0B; }
.status-waiting { background: rgba(59, 130, 246, 0.15); color: #93C5FD; border: 1px solid rgba(59, 130, 246, 0.3); }
.status-waiting::before { background: #3B82F6; animation: pulse-blue 2s infinite; }
.status-working { background: rgba(16, 185, 129, 0.15); color: #6EE7B7; border: 1px solid rgba(16, 185, 129, 0.3); }
.status-working::before { background: #10B981; animation: pulse-green 1.5s infinite; }
@keyframes pulse-blue {
    0%, 100% { box-shadow: 0 0 0 0 rgba(59, 130, 246, 0.4); }
    50% { box-shadow: 0 0 0 6px rgba(59, 130, 246, 0); }
}
@keyframes pulse-green {
    0%, 100% { box-shadow: 0 0 0 0 rgba(16, 185, 129, 0.4); }
    50% { box-shadow: 0 0 0 6px rgba(16, 185, 129, 0); }
}
#main-content { flex: 1 !important; min-height: 0 !important; overflow: hidden !important; gap: 20px !important; margin: 0 !important; }
#left-panel {
    height: 100% !important; overflow-y: auto !important; overflow-x: hidden !important;
    padding-right: 12px !important; display: flex !important; flex-direction: column !important; gap: 16px !important;
}
#left-panel::-webkit-scrollbar { width: 6px; }
#left-panel::-webkit-scrollbar-track { background: transparent; }
#left-panel::-webkit-scrollbar-thumb { background: var(--border-color); border-radius: 3px; }
#right-panel { height: 100% !important; display: flex !important; flex-direction: column !important; overflow: hidden !important; }
.stats-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; }
.stat-card {
    background: var(--bg-card); backdrop-filter: blur(8px);
    border: 1px solid var(--border-color); border-radius: var(--radius-md);
    padding: 16px; text-align: center; transition: var(--transition);
    position: relative; overflow: hidden;
}
.stat-card::before {
    content: ""; position: absolute; top: 0; left: 0; right: 0; height: 2px;
    background: linear-gradient(90deg, transparent, var(--accent-primary), transparent);
    opacity: 0; transition: var(--transition);
}
.stat-card:hover { border-color: var(--border-hover); transform: translateY(-4px); box-shadow: var(--shadow-glow); }
.stat-card:hover::before { opacity: 1; }
.stat-value { 
    font-size: 24px; font-weight: 700; color: var(--text-primary); 
    font-family: 'JetBrains Mono', 'Fira Code', monospace; margin-bottom: 4px; letter-spacing: -0.5px;
}
.stat-value.stat-success { color: var(--accent-success); }
.stat-value.stat-error { color: var(--accent-error); }
.stat-label { font-size: 11px; color: var(--text-muted); text-transform: uppercase; letter-spacing: 1px; font-weight: 600; }
.last-events {
    display: flex; flex-direction: column; gap: 10px; padding: 16px;
    background: var(--bg-card); backdrop-filter: blur(8px);
    border: 1px solid var(--border-color); border-radius: var(--radius-md); font-size: 12px; 
}
.last-events .event-row { display: flex; justify-content: space-between; align-items: center; }
.last-events .label { color: var(--text-secondary); font-weight: 500; display: flex; align-items: center; gap: 6px; }
.last-events .value { 
    color: var(--text-primary); font-family: 'JetBrains Mono', monospace; font-size: 11px;
    background: rgba(255,255,255,0.05); padding: 4px 8px; border-radius: 6px;
}
.control-panel { display: flex; flex-direction: column; gap: 10px; }
.control-btn {
    background: linear-gradient(135deg, rgba(59, 130, 246, 0.1), rgba(59, 130, 246, 0.05)) !important; 
    border: 1px solid rgba(59, 130, 246, 0.3) !important; color: #93C5FD !important; 
    border-radius: 10px !important; padding: 12px 16px !important; font-size: 13px !important; 
    font-weight: 600 !important; cursor: pointer !important; transition: var(--transition) !important; 
    width: 100% !important; display: flex !important; align-items: center !important; justify-content: center !important; gap: 8px !important;
}
.control-btn:hover { 
    background: linear-gradient(135deg, rgba(59, 130, 246, 0.2), rgba(59, 130, 246, 0.1)) !important; 
    border-color: var(--accent-primary) !important; transform: translateY(-2px);
    box-shadow: 0 4px 12px rgba(59, 130, 246, 0.2) !important;
}
.filter-bar { display: flex; flex-direction: column; gap: 12px; }
.filter-select, .search-input {
    background: var(--bg-card) !important; border: 1px solid var(--border-color) !important;
    color: var(--text-primary) !important; border-radius: 10px !important;
    padding: 10px 14px !important; font-size: 13px !important; transition: var(--transition) !important;
}
.filter-select:focus, .search-input:focus {
    border-color: var(--accent-primary) !important; box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.1) !important;
}
.log-panel {
    flex: 1 !important; min-height: 0 !important; height: 100% !important; margin: 0 !important;
    overflow-y: auto !important; background: #050810 !important;
    border: 1px solid var(--border-color); border-radius: var(--radius-lg);
    padding: 0 !important; font-family: 'JetBrains Mono', 'Fira Code', monospace;
    font-size: 12px; line-height: 1.6; box-shadow: inset 0 2px 10px rgba(0,0,0,0.5);
    display: flex !important; flex-direction: column !important;
}
.log-header {
    padding: 12px 16px; background: rgba(255,255,255,0.03); border-bottom: 1px solid var(--border-color);
    display: flex; align-items: center; gap: 8px; flex-shrink: 0;
}
.log-dot { width: 12px; height: 12px; border-radius: 50%; }
.log-dot.red { background: #EF4444; }
.log-dot.yellow { background: #F59E0B; }
.log-dot.green { background: #10B981; }
.log-title { color: var(--text-muted); font-size: 12px; font-weight: 500; margin-left: 8px; }
.log-content { flex: 1; overflow-y: auto; padding: 16px; }
.log-content::-webkit-scrollbar { width: 8px; }
.log-content::-webkit-scrollbar-track { background: transparent; }
.log-content::-webkit-scrollbar-thumb { background: rgba(255,255,255,0.1); border-radius: 4px; }
.log-content::-webkit-scrollbar-thumb:hover { background: rgba(255,255,255,0.2); }
.log-entry {
    padding: 6px 10px; border-radius: 6px; margin-bottom: 4px;
    display: flex; align-items: flex-start; gap: 10px; transition: background 0.2s;
}
.log-entry:hover { background: rgba(255,255,255,0.03); }
.log-ts { color: #4B5563; font-size: 11px; flex-shrink: 0; min-width: 70px; }
.log-level {
    font-size: 10px; font-weight: 700; padding: 2px 6px; border-radius: 4px;
    text-transform: uppercase; flex-shrink: 0; min-width: 50px; text-align: center;
}
.log-level.info { background: rgba(59, 130, 246, 0.15); color: #60A5FA; }
.log-level.success { background: rgba(16, 185, 129, 0.15); color: #34D399; }
.log-level.error { background: rgba(239, 68, 68, 0.15); color: #F87171; }
.log-msg { color: #D1D5DB; word-break: break-all; flex: 1; }
.log-count {
    color: #9CA3AF; font-size: 10px; background: rgba(255,255,255,0.05);
    padding: 2px 6px; border-radius: 10px; flex-shrink: 0;
}
.gradio-container .block, .gradio-container .wrap, .gradio-container .form {
    background: transparent !important; border: none !important;
    box-shadow: none !important; margin: 0 !important; padding: 0 !important;
}
.gradio-container input, .gradio-container textarea, .gradio-container select {
    background: var(--bg-card) !important; border: 1px solid var(--border-color) !important; color: var(--text-primary) !important;
}
.gradio-container label { color: var(--text-secondary) !important; font-size: 12px !important; font-weight: 600 !important; margin-bottom: 6px !important; }
"""

# ================= Gradio 界面 =================
# 修改点 1: 移除 Blocks 构造函数中的 css 和 theme
with gr.Blocks(title="Vjudge 自动机") as app:
    
    gr.Markdown("# Vjudge 自动机")
    
    with gr.Row(elem_classes="header-section"):
        status_display = gr.HTML(value="<span class='status-badge status-inactive'>未启动</span>")
    
    with gr.Row(elem_id="main-content"):
        with gr.Column(scale=1, min_width=320, elem_id="left-panel"):
            stats_display = gr.HTML()
            with gr.Column(elem_classes="control-panel"):
                reset_btn = gr.Button("🔄 重置统计", variant="secondary", elem_classes="control-btn")
                export_btn = gr.Button("📥 导出日志", variant="secondary", elem_classes="control-btn")
            with gr.Column(elem_classes="filter-bar"):
                filter_dropdown = gr.Dropdown(choices=["all", "info", "success", "error"], value="all", label="日志级别", elem_classes="filter-select", interactive=True)
                search_input = gr.Textbox(placeholder="搜索日志内容...", label="搜索", elem_classes="search-input", interactive=True)
            export_output = gr.Textbox(label="导出的日志", visible=False)
            
        with gr.Column(scale=2, elem_id="right-panel"):
            log_display = gr.HTML(label="运行日志", elem_classes="log-panel", value="<span style='color:var(--text-muted);font-style:italic'>初始化中...</span>")
            
    reset_btn.click(reset_stats, outputs=[stats_display])
    export_btn.click(export_logs, outputs=[export_output]).then(lambda: gr.update(visible=True), outputs=[export_output])
    
    filter_dropdown.change(lambda lvl, txt: init_and_update(lvl, txt), inputs=[filter_dropdown, search_input], outputs=[status_display, stats_display, log_display, filter_dropdown, search_input])
    search_input.change(lambda txt, lvl: init_and_update(lvl, txt), inputs=[search_input, filter_dropdown], outputs=[status_display, stats_display, log_display, filter_dropdown, search_input])
    
    app.load(lambda: init_and_update("all", ""), outputs=[status_display, stats_display, log_display, filter_dropdown, search_input])
    
    timer = gr.Timer(2.0)
    timer.tick(lambda lvl, txt: init_and_update(lvl, txt), inputs=[filter_dropdown, search_input], outputs=[status_display, stats_display, log_display, filter_dropdown, search_input])

if __name__ == "__main__":
    warnings.filterwarnings("ignore", message=".*parameters have been moved.*")
    warnings.filterwarnings("ignore", message=".*HTTP_422.*")
    warnings.filterwarnings("ignore", category=DeprecationWarning)
    warnings.filterwarnings("ignore", category=UserWarning)
    
    os.environ["PYTHONIOENCODING"] = "utf-8"
    os.environ["TZ"] = "UTC-8"
    if hasattr(time, "tzset"): time.tzset()
    
    logging.getLogger("gradio").setLevel(logging.ERROR)
    logging.getLogger("starlette").setLevel(logging.ERROR)
    logging.getLogger("uvicorn").setLevel(logging.ERROR)
    logging.getLogger("httpx").setLevel(logging.ERROR)
    logging.getLogger("httpcore").setLevel(logging.ERROR)
    
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s", handlers=[logging.StreamHandler(sys.stdout)])
    threading.Thread(target=monitor_resources, daemon=True).start()
    log("系统初始化完成", "info")
    
    # 修改点 2: 在 launch 中传入 css 和 theme，并确保端口处理健壮
    app.queue().launch(
        server_name="0.0.0.0",
        server_port=CONFIG["SERVER_PORT"],
        inbrowser=False,
        share=CONFIG["GRADIO_SHARE"],
        css=custom_css,  # 移到这里
        theme=gr.themes.Soft(primary_hue="slate")  # 移到这里
    )