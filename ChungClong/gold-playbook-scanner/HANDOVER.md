# 黃金區域分析平台 · 交接文件

> **Gold Playbook Scanner** — 由「逐個 Playbook 評分」重構為「由上而下關鍵區域分析」
> 主力時框: 1h → 4h → 1d，5m/15m 只用作入場 timing 確認

---

## 目錄

1. [專案概覽](#1-專案概覽)
2. [部署資訊](#2-部署資訊)
3. [檔案結構](#3-檔案結構)
4. [後端架構 (Python / Flask)](#4-後端架構-python--flask)
5. [前端架構 (HTML / JS)](#5-前端架構-html--js)
6. [API 端點](#6-api-端點)
7. [核心功能說明](#7-核心功能說明)
8. [使用者操作指南 (User Flow)](#8-使用者操作指南-user-flow)
9. [開發者修改指南](#9-開發者修改指南)
10. [已知問題與注意事項](#10-已知問題與注意事項)
11. [交易規則 (來自「投機先要溫功課」)](#11-交易規則-來自投機先要溫功課)

---

## 1. 專案概覽

**黃金區域分析平台** 是一個專為 XAUUSD (黃金) 短線交易者設計的技術分析工具，提供每日關鍵區域、交易策略劇本、以及可視化圖表輔助決策。

### 核心流程

```
價錢數據 (Twelve Data API)
    ↓
由上而下 3 時框分析 (1h → 4h → 1d)
    ↓
技術指標計算: RSI(14) + 背馳偵測 + 成交量趨勢
    ↓
關鍵區域偵測 (S/R Confluence)
    ↓
每個區域 2 個行動方案: 被拒 / 突破
    ↓
今日交易計劃 + 每日動態劇本 A/B/C
    ↓
前端顯示: K 線 + 成交量柱 + RSI 副圖 + 金色線 + 策略線 + 區域卡 + 策略提示
```

### 技術棧

| 層級 | 技術 |
|------|------|
| 後端 | Python 3.11, Flask 3.1, gunicorn |
| 前端 | 原生 HTML + JS, Lightweight Charts 4.1 (TradingView) |
| 數據 | Twelve Data API (免費: 800 次/日, 8 次/分) |
| 部署 | Hugging Face Spaces (Docker), 備份 GitHub |

---

## 2. 部署資訊

### 生產環境 (HF Spaces)

| 項目 | 資訊 |
|------|------|
| **網址** | https://chungclong-gold-playbook-scanner.hf.space |
| **HF 倉庫** | `ChungClong/gold-playbook-scanner` |
| **HF Remote** | `https://huggingface.co/spaces/ChungClong/gold-playbook-scanner` |
| **HF Token** | `hf_...` (見 Secrets Management) |
| **GitHub 備份** | `https://github.com/samuel94chung-del/gold-playbook-scanner` |

### 部署方法

```bash
# 1. 本地修改後
cd /home/gold-playbook-scanner

# 2. 確認修改
git status

# 3. Commit + Push 到 HF Spaces (auto-build Docker image)
git add -A
git commit -m "改動描述"
git push https://ChungClong:<HF_TOKEN>@huggingface.co/spaces/ChungClong/gold-playbook-scanner main:main

# 4. 等待約 2-3 分鐘 HF 自動 build + deploy
# 5. 如果瀏覽器有 cache，用 Ctrl+Shift+R 強制 refresh
```

### 本地測試

```bash
cd /home/gold-playbook-scanner/backend
python3 server.py
# 然後開 http://localhost:7860
```

---

## 3. 檔案結構

```
gold-playbook-scanner/
├── backend/
│   ├── server.py          # Flask API 主程式 + 路由
│   ├── zones.py           # [核心] 關鍵區域偵測 + 行動方案 + today_plan + daily_scenarios
│   ├── data_feed.py       # Twelve Data API 數據擷取 + 用量計數器
│   ├── playbooks.py       # 舊版 Playbook 評分 (保留做參考)
│   ├── sizing.py          # 持倉量計算 (3 階段資金管理)
│   └── indicators.py      # 技術指標 (ATR, MA, 趨勢分類)
├── frontend/
│   └── index.html         # [核心] 單頁前端 (所有 UI + JS 邏輯)
├── wsgi.py                # Gunicorn 入口
├── Dockerfile             # HF Spaces Docker 配置
├── requirements.txt       # Python 依賴
├── HANDOVER.md            # 本文件 (交接手冊)
└── README.md              # 簡介
```

---

## 4. 後端架構 (Python / Flask)

### `server.py` — 主程式

- **Flask app** 提供靜態檔案服務 (frontend/) + REST API
- 3 個 API 端點 (見 [API 端點](#6-api-端點))
- 主要函數 `scan_all()`: 輪詢 1h/4h/1d 三個時框，逐個 fetch 數據 → 偵測區域 → 計算行動方案

### `zones.py` — 核心邏輯 (595 行)

| 函數 | 作用 |
|------|------|
| `detect_zones(candles, interval)` | 偵測 S/R 區域 (MA, swing H/L, 整數位, 通道, Fib, 箱體) |
| `compute_zone_actions(zone, candles, capital, trend)` | 為每個 zone 計算被拒/突破 2 個方案 |
| `cluster_zones(levels)` | 將相近水平聚合成 zone |
| `today_plan(frames, meta)` | 生成今日交易計劃 (大方向 + 首選/次選/避開) |
| `daily_scenarios(frames, meta, capital)` | 每日動態劇本 A/B/C |

**Zone 結構**:
```python
{
    "type": "resistance" | "support",
    "top": 4048.0,          # 區域頂
    "bottom": 4041.0,        # 區域底
    "mid": 4044.5,           # 中位
    "confluence": 3,         # ★ 數 (1-5)
    "touches": 11,           # 觸碰次數
    "components": ["Fib 0.618", "整數位 4000", ...],
    "actions": {
        "rejected": { "direction": "short", "entry": ..., "stop": ..., "target1": ..., ... },
        "broken": { "direction": "long", "entry": ..., "stop": ..., "target1": ..., ... }
    }
}
```

### `indicators.py` — 技術指標

| 函數 | 作用 |
|------|------|
| `sma(values, period)` | 簡單移動平均線 |
| `smma(values, period)` | 平滑移動平均線 (Wilder's) |
| `atr(candles, period=14)` | ATR 波動率 |
| `classify_trend(candles)` | 趨勢分類 (up/down/side) + MA 排列 + 強度 |
| `swing_points(candles)` | 擺動高點/低點偵測 |
| `volume_trend(candles, period=10)` | 成交量趨勢 (rising/falling/flat) |
| `fib_levels(low, high)` | 黃金比率回調水平 |
| `candle_body_ratio(c)` | K 線實體/影線比例 |
| `rsi(candles, period=14)` | Wilder's RSI 計算，返回每支 K 線 RSI 值 |
| `rsi_divergence(candles, rsi_vals)` | 價格/RSI 背馳偵測 (牛/熊背馳 + 強度評分 + 超買超賣提示) |

### `data_feed.py` — 數據擷取

- Twelve Data API key: 設為環境變數 `TWELVE_DATA_API_KEY` (見 data_feed.py)
- 可用環境變數 `TWELVE_DATA_API_KEY` 覆蓋
- 用量計數器：每日 UTC 0 時重設，上限 800 次/日，8 次/分
- 支援時框: 1h, 4h, 1d

### `sizing.py` — 持倉量計算

- 3 階段資金管理: 保守 2%, 中性 5%, 進取 10%
- 計算公式: 1R = 本金 × 風險% / |入場 - 止損|
- 配合 3 級目標 (R:R 遞增)

### `playbooks.py` — 舊版保留

舊版 6 個 Playbook 評分系統，保留做參考，已非主角。可安全刪除但建議保留。

---

## 5. 前端架構 (HTML / JS)

### 單頁 HTML (`frontend/index.html`, ~1130 行)

所有 CSS + HTML + JS 集中喺一個檔案。Lightweight Charts 4.1 透過 CDN 載入。

### 關鍵 JS 變數 (Global State)

| 變數 | 用途 |
|------|------|
| `currentData` | 最近一次 API 回應 (`/api/scan_all`) |
| `currentFrameIdx` | 當前顯示時框 (0=1h, 1=4h, 2=1d) |
| `activeZoneZi` | 當前活躍 zone index (null = 冇) |
| `goldLinesOn` | 金色雙線顯示開關 |
| `strategyOn` | 策略線顯示開關 |
| `activeZoneAction` | 當前策略 action ('rejected' / 'broken') |
| `currentScenarios` | 每日動態劇本數據 |
| `volumeSeries` | Lightweight Charts 成交量柱 (HistogramSeries) |
| `rsiChart` | RSI 副圖 chart instance |
| `rsiLineSeries` | RSI 線 (LineSeries) |

### 主要 JS 函數

| 函數 | 作用 |
|------|------|
| `scanAll()` | 呼叫 API + 渲染全部 |
| `renderAll(d)` | 入口: 渲染 plan banner + scenarios + trend dash + zone cards + chart |
| `renderPlanBanner(d)` | 今日交易計劃 banner |
| `renderScenarios(d)` | 每日動態劇本 A/B/C |
| `renderTrendDash(d)` | 三時框趨勢 dashboard |
| `renderZonesForFrame(idx)` | 渲染 zone card 列表 |
| `drawChartWithZones(idx)` | 畫 K 線 + 成交量柱 + RSI 線 + 金色線 + 策略線 |
| `renderZoneOverlay()` | 圖上 overlay (提示欄 + 開關掣) |
| `renderStrategyTips(frame)` | 成交量 + RSI 策略提示欄 |
| `showZoneOnChart(zi)` | 顯示金色雙線 |
| `showStrategyOnChart(zi, action)` | 顯示策略線 (入場/止損/TP) |
| `toggleGoldLines()` | 切換金色線 |
| `toggleStrategyFromChart()` | 切換策略線 |
| `hideAllZones()` | 隱藏所有線 |
| `switchFrame(iv)` | 切換時框 |
| `switchScenario(id)` | 切換劇本 A/B/C |
| `renderScenarioBody(id)` | 渲染單個劇本內容 |
| `highlightZone(zi, action)` | 畫入場/止損/TP level lines |
| `clearLevels()` | 清策略線 |
| `clearZones()` | 清金色線 + 策略邊界線 |
| `renderDetailCard(zone, action)` | 顯示詳情卡 (已移除，但保留函數) |

### 圖表構成

```
┌─────────────────────────────────────┐
│  K 線 (candleSeries)                │
│  現價線 (dotted, priceLine)          │
│  金色雙線 (實心 2px, priceLine)      │
│  策略邊界線 (虛線 1px, priceLine)    │
│  入場/止損/TP 線 (level lines)       │
│  成交量柱 (HistogramSeries, bottom)  │
│  overlay (提示欄 + 開關掣)           │
├─────────────────────────────────────┤
│  RSI 副圖 (LineSeries, 紫色)         │
│  超買 70 線 (紅色虛線)               │
│  超賣 30 線 (綠色虛線)               │
│  中線 50 (灰色虛線)                  │
└─────────────────────────────────────┘
```

所有線都畫喺 `candleSeries` 上面嘅 `priceLine`，確保縮放平移時永遠顯示。

---

## 6. API 端點

### `GET /` — 前端頁面
回傳 `frontend/index.html`

### `GET /api/scan_all?symbol=XAUUSD&capital=10000`

主力 API。掃描 1h/4h/1d 三個時框，回傳完整分析。

**Response 結構**:
```json
{
    "symbol": "XAUUSD",
    "capital": 10000,
    "intervals": ["1h", "4h", "1d"],
"frames": [
        {
            "interval": "1h",
            "trend": { "trend": "side", "ma21": ..., "ma50": ..., "ma200": ... },
            "atr": 12.39,
            "rsi": 30.87,             // 最新 RSI(14) 值
            "rsi_div": {              // RSI 背馳偵測
                "type": "none"|"bearish"|"bullish",
                "strength": 0-3,
                "last_rsi": 30.9,
                "ob_os": "超賣區 (RSI ≤ 30)",
                "note": "..."
            },
            "last_close": 4010.61,
            "zones": [ ... ],
            "zone_count": 6,
            "chart": [ { "t": ..., "o": ..., "h": ..., "l": ..., "c": ..., "v": 1234 } ],
            "rsi_chart": [ null, null, ..., 30.9, ... ],  // RSI 序列 (同 chart 長度)
            "ready": [ ... ],
            "ready_count": 0
        },
        { "interval": "4h", ... },
        { "interval": "1d", ... }
    ],
    "today_plan": {
        "big_direction": "down",
        "dir_emoji": "📉",
        "dir_text": "做淡為主",
        "d1_trend": "side",
        "h4_trend": "down",
        "h1_trend": "side",
        "primary": { "zone": ..., "action": "rejected", "reason": "...", "risk": "2%" },
        "secondary": { ... },
        "avoid": { ... },
        "price": 4010.61
    },
    "daily_scenarios": {
        "big_direction": "down",
        "price": 4023.63,
        "nearest_resistance": {"top": 4048, "bottom": 4041, "confluence": 3},
        "nearest_support": {"top": 4020.8, "bottom": 3997.4, "confluence": 5},
        "scenarios": {
            "A": { "title": "升穿 ...", "tag": "突破做多", "trigger": "...", "entry": ..., "stop": ..., ... },
            "B": { ... },
            "C": { ... }
        },
        "priority_note": "順大勢 ...",
        "rule": "所有劇本均以 1H 收市確認為準"
    },
    "meta": { "currency": "USD", "symbol": "XAU/USD", ... },
    "total_zones": 17
}
```

### `GET /api/usage` — API 用量

```json
{ "date": "2026-07-20", "count": 42, "limit": 800, "remaining": 758 }
```

### `GET /api/scan?symbol=XAUUSD&interval=1h&capital=10000` — 舊版

保留做參考，單一時框舊 playbook 結果。

---

## 7. 核心功能說明

### 關鍵區域 (Zones)

- 6 種 S/R 來源: MA, swing H/L, 整數位, 通道邊, Fib, 箱體
- 每個 zone 用 confluence 評分 (1-5★)，重疊越多 ★ 越多
- 每個 zone 有 2 個行動方案，互為相反方向

### 今日交易計劃 (Today's Plan)

- 日線/4H/1H 趨勢優先級: 日線 > 4H > 1H
- 如果日線係 side 但 4H 有方向，以 4H 為準
- 自動揀最接近現價嘅順勢 zone 做首選

### 每日動態劇本 (Daily Scenarios)

- 劇本 A: 升穿最近阻力 → 做多
- 劇本 B: 跌穿最近支持 → 做淡
- 劇本 C: 區間震盪 → 觀察/輕倉

每個劇本有: 觸發條件、入場、止損、目標①②、R:R、注碼表、對應 playbook

### 成交量柱 (Volume Histogram)

- 圖表最底 15% 位置顯示，獨立價格軸，唔干擾 K 線
- 綠色柱 = 該 K 線收市升，紅色柱 = 收市跌
- 全透明顯示，視覺上唔會搶 attention
- 自動每時框切換同步更新

### RSI 副圖 (RSI Sub-chart)

- 圖表正下方 90px 高嘅 RSI(14) 線圖
- 紫色線，線寬 2px
- 3 條水平參考線: 30 (超賣, 綠虛)、50 (中性, 灰虛)、70 (超買, 紅虛)
- 右上角 RSI 狀態標籤: 🔴 超買 / 🟢 超賣 / 正常
- 主圖同 RSI 圖時間軸同步，縮放平移一齊郁

### 策略提示欄 (Strategy Tips)

- Zone card 下方自動根據當前 RSI + 成交量生成提示
- RSI 超買 + 阻力區 → 順勢做淡信號增強
- RSI 超賣 + 支持區 → 順勢做多信號增強
- 成交量異常放大 → 大戶部署 / 確認訊號
- RSI 背馳 → 潛在轉勢警告

### 時框趨勢卡 (Trend Dashboard)

每個時框顯示:
- 價錢, 趨勢方向, MA21/50/200, ATR
- RSI(14) 值 (超買/超賣標記)
- 最新成交量
- RSI 背馳提示

### Zone card

每個 zone card 顯示:
- RSI 當前值 + 背馳狀態
- 最新成交量

### 圖表交互

- 金色雙線: 從 zone card 按「顯示喺圖上」觸發，顯示兩條實心金線 (頂+底)
- 策略線: 從 action tab 按「顯示呢個策略喺圖上」觸發，顯示入場/止損/TP 線
- 兩種線獨立開關，可以同時顯示
- 圖上提示欄有獨立掣控制
- 點擊圖上任何位置 = 切換策略線顯示/隱藏

---

## 8. 使用者操作指南 (User Flow)

### 每日使用流程

```
1. 打開網站 https://chungclong-gold-playbook-scanner.hf.space
    ↓
2. 睇「今日交易計劃」banner → 知道大方向 + 首選入場區
    ↓
3. 睇三時框趨勢 dashboard → 確認日線/4H/1H 方向 + RSI 狀態 + 成交量
    ↓
4. 睇圖表底部成交量柱 → 確認有冇大戶活動 (異常放量 = 信號)
    ↓
5. 睇圖表下方 RSI 副圖 → 確認超買/超賣/背馳
    ↓
6. 睇「成交量 + RSI 策略提示」欄 → 自動生成嘅入場建議
    ↓
7. 捲落去「每日動態劇本」→ 睇三個劇本揀玩法
    ↓
8. 搵 1H 區域卡 → 睇 zone confluence + RSI 狀態 + 觸碰次數
    ↓
9. 撳「顯示喺圖上 (金色區域)」→ 圖上出現兩條金色實線
    ↓
10. 點擊圖上金色區域 → 切出策略線 (入場/止損/TP)
    ↓
11. 用 15m (TradingView) 搵精準入場 timing
```

### 劇本收埋

劇本區右上角有「▼ 收埋」掣，可以收埋詳細內容，節省位置。

### 時框切換

1H / 4H / 日線 三個 tab 切換，zone card 同圖表會同步更新。

---

## 9. 開發者修改指南

### 常見修改需求

#### 1. 修改關鍵區域偵測邏輯

編輯 `backend/zones.py`:
- `detect_zones()`: 調整 S/R 來源嘅靈敏度
- `cluster_zones()`: 調整 zone 聚合距離 (threshold)
- `compute_zone_actions()`: 調整入場/止損/目標計算方式

#### 2. 修改前端 UI 或交互

編輯 `frontend/index.html`:
- CSS: 開頭 `:root` 變數改顏色主題
- HTML: 中間結構區
- JS: 底部 `<script>` 區塊

#### 3. 新增 API 端點

編輯 `backend/server.py`，加新 route 函數。

#### 4. 修改 RSI 參數

編輯 `backend/indicators.py`:
- `rsi(candles, period=14)`: 改 `period` 參數 (預設 14)
- `rsi_divergence(candles, rsi_vals, lookback=20)`: 改 `lookback` 參數

前端 RSI 超買/超賣線: 編輯 `initChart()` 入面 `value: 70` / `value: 30`

#### 5. 修改成交量柱外觀

編輯 `frontend/index.html`:
- `initChart()` 入面 `scaleMargins:{top:0.82,bottom:0}` 控制柱高度
- `drawChartWithZones()` 入面 `color: c.c >= c.o ? 'rgba(63,185,80,0.35)' : 'rgba(242,95,92,0.35)'` 控制顏色

#### 6. 修改策略提示邏輯

編輯 `frontend/index.html` 入面 `renderStrategyTips()` 函數。

#### 7. 修改圖表時間範圍

`drawChartWithZones()` 入面 `cs[-300:]` 控制 K 線數量。

#### 8. 修改注碼計算

編輯 `backend/sizing.py`。

#### 9. 切換數據源

編輯 `backend/data_feed.py`:
- 改 API key / URL
- 或者改為 mock 數據 (測試用)

### 建議開發流程

```bash
# 1. 本地改
cd /home/gold-playbook-scanner/backend
python3 server.py    # 本地測試 http://localhost:7860

# 2. 改完 commit
cd /home/gold-playbook-scanner
git add -A
git commit -m "改動說明"

# 3. Push 到 HF (自動 build)
git push https://ChungClong:<HF_TOKEN>@huggingface.co/spaces/ChungClong/gold-playbook-scanner main:main

# 4. 等 2-3 分鐘，refresh 瀏覽器
```

### 注意 JS 語法

前端 JS 全在一個檔案，改完後建議檢查 syntax:

```bash
python3 -c "
import re
with open('frontend/index.html') as f: html = f.read()
scripts = re.findall(r'<script>(.*?)</script>', html, re.DOTALL)
with open('/tmp/check.js','w') as f:
    for s in scripts: f.write(s + '\n')
"
node --check /tmp/check.js
```

---

## 10. 已知問題與注意事項

### 技術限制

| 問題 | 說明 |
|------|------|
| **Twelve Data 免費限制** | 每日 800 次/8 次每分鐘。每次 scan_all 用 3 次 (1h/4h/1d)。理論上每日可 scan ~266 次 |
| **HF Docker 構建時間** | 每次 push 後約 2-3 分鐘先 build 好 |
| **瀏覽器快取** | 更新後要用 Ctrl+Shift+R 強制 refresh |
| **Lightweight Charts 版本** | 4.1.3 版，唔支援 fill between series |
| **RSI 計算** | 用 Wilder's smoothing，頭 14 支 K 線 RSI 為 null |
| **成交量單位** | 來自 Twelve Data，以合約數計 (唔係美元) |

### 已知前端邊界情況

- 金色雙線同策略線可以同時開，但圖上線太多會亂 — 建議用提示欄開關掣管理
- 切換時框時，如果之前 active zone 存在，zone card highlight 會重置
- 劇本收埋狀態唔會 persist (refresh 後重新展開)
- RSI 副圖同主圖時間軸同步，但 scroll/scale 只由主圖控制 (RSI 圖 handleScroll/handleScale = false)

### 安全注意

- HF Token 硬編碼喺呢份文件，如果需要重新輪換就改 HF Spaces 設定
- Twelve Data API key 同樣硬編碼，建議用環境變數 `TWELVE_DATA_API_KEY` 覆蓋
- 所有交易訊號僅供參考，唔構成投資建議

---

## 11. 交易規則 (來自「投機先要溫功課」)

### 核心規則

1. **收市確認**: 等 candle 收市確認 (mid-candle wicks 不計)
2. **最小 R:R 1.5**: 每筆交易最少 1.5 倍風險回報
3. **不逆大勢**: 不要逆著較高時間框架的趨勢交易
4. **止損不提早移動**: 不要過早將止損移到 break-even

### 7 大交易 Playbook

| # | 名稱 | 使用時機 |
|---|------|---------|
| 1 | 順勢交易 (Trend Following) | 趨勢明確時 |
| 2 | 趨勢終結 (Trend Exhaustion) | 趨勢末段，反轉信號 |
| 3 | 突破交易 (Breakout) | 關鍵位突破，確認後入 |
| 4 | 假突破 (Fakeout) | 假突破後的逆向操作 |
| 5 | S/R 被拒 (S/R Confluence) | 關鍵區被拒反轉 |
| 6 | 整理區選擇 (Consolidation) | 區間震盪時 |
| 7 | 牛旗 (Bull Flag) | 強勢回調後 |

### 資金管理 (3 階段)

| 風險級別 | 百分比 | 本金 $10,000 | 使用時機 |
|---------|--------|-------------|---------|
| 保守 (Conservative) | 2% | $200 | 逆勢 / 不確定 |
| 中性 (Moderate) | 5% | $500 | 正常順勢 |
| 進取 (Aggressive) | 10% | $1,000 | 高信心順勢 |

### 黃金多時框分析流程

```
日線 (1d) → 睇大方向 / 通道
    ↓
4H → 確認趨勢 / 搵 confluence zone
    ↓
1H → 最接近現價嘅關鍵區域
    ↓
15m → 入場 timing 確認 (TradingView)
```

---

## 附錄: Git 版本歷史摘要

| Tag | 改動重點 |
|-----|---------|
| v6.0 | 成交量柱 + RSI 副圖 + 策略提示欄 + 背馳偵測 |
| v5.3 | 金色線改畫喺 candleSeries，永遠跟圖移動 |
| v5.2 | 頂部提示欄加獨立金色雙線開關掣 |
| v5.1 | 金色雙線改用 chart priceLine 畫 |
| v5.0 | 金色雙線 + 移除 detail card + 劇本收埋 |
| v4.1 | 雙向切換: 金色區域 ↔ 策略線 |
| v4.0 | 每個 zone 單獨控制，金色同策略互斥 |
| v3.1 | 圖上可點擊嘅關鍵區域 |
| v3.0 | 每日動態劇本系統 |
| v2.1 | 整走 alert + zone toggle + 策略劇本 |
| v2.0 | 由上而下區域分析 (1h/4h/1d) |
| v1.x | 舊版: 5m/15m/1h playbook 評分 |

---

*文件最後更新: 2026-07-28*
*作者: Higgsfield AI Agent (Supercomputer)*