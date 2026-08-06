"""
微交易模組 (Micro Scalp) — 獨立於主力區域分析，專攻 1-3 分鐘超短線。

來源: 用戶提供嘅「微交易 前設」文件 (3 個機械式短炒策略)。
時框: 3 分鐘 (由 1 分鐘 K 線 resample 而成，因為 Twelve Data 冇原生 3min interval)。

3 個策略:
  策略一 (S/R 二次回測):  HTF 大支持/阻力位，第 2 次回測/反彈才切入。
      SL = 前頂/底 ± $2 buffer，TP = entry ± $8-10 (最少 1:2 RR)。
  策略二 (BOS + 動能突破): 見頂/見底 BOS 後出現強力大陽/大陰燭，第 2 支同方向燭切入。
      SL = 同一支或前一支燭嘅頂/底，TP = $8-10。
  策略三 (順勢 + 細燭確認): 大陽/大陰燭後出現細少幼身燭 (縮量整理)，之後同方向再突破切入。
      SL = 前一支燭頂/底，TP = $8-10。

呢個模組淨係做「偵測 + 建議」，唔會落單。所有輸出都要人手確認先可以用。
"""
from __future__ import annotations
from typing import List, Dict, Optional
import indicators as I
import sizing

Candle = Dict[str, float]

# ── 微交易固定參數 (跟返文件嘅 back-test 設定) ──────────────────────
SL_BUFFER = 2.0        # 前頂/底 額外 buffer ($)
TP_MIN = 8.0           # TP 下限 ($)
TP_MAX = 10.0          # TP 上限 ($)
MIN_RR = 1.5           # 最少 R:R (文件講 1:2 以上先考慮，呢度用 1.5 做寬鬆下限)


def _round(v, dp=2):
    try:
        return round(float(v), dp)
    except (TypeError, ValueError):
        return None


# ═══════════ 1. Resample 1min → 3min ═══════════
def resample(candles: List[Candle], bucket_minutes: int = 3) -> List[Candle]:
    """將細時框 K 線 (例如 1min) 聚合做粗時框 (例如 3min)。
    以 UTC epoch 對齊 bucket_minutes 嘅倍數做分組邊界，match TradingView 慣例。"""
    if not candles:
        return []
    bucket_s = bucket_minutes * 60
    out: List[Candle] = []
    cur = None
    cur_bucket = None
    for c in candles:
        b = int(c["t"]) // bucket_s * bucket_s
        if cur is None or b != cur_bucket:
            if cur is not None:
                out.append(cur)
            cur_bucket = b
            cur = {"t": b, "o": c["o"], "h": c["h"], "l": c["l"], "c": c["c"],
                   "v": c.get("v", 0) or 0}
        else:
            cur["h"] = max(cur["h"], c["h"])
            cur["l"] = min(cur["l"], c["l"])
            cur["c"] = c["c"]
            cur["v"] += c.get("v", 0) or 0
    if cur is not None:
        out.append(cur)
    return out


# ═══════════ 2. 燭身分類 ═══════════
def _is_strong_candle(c: Candle, atr_val: float) -> bool:
    """大陽/大陰燭: 實體佔比高 + 波幅明顯大過 ATR"""
    if atr_val <= 0:
        return False
    br = I.candle_body_ratio(c)
    rng = c["h"] - c["l"]
    return br["body_pct"] >= 0.55 and rng >= atr_val * 1.1


def _is_thin_candle(c: Candle, atr_val: float) -> bool:
    """细少幼身燭: 細實體 + 細波幅 (縮量整理，蓄勢待發)"""
    if atr_val <= 0:
        return False
    br = I.candle_body_ratio(c)
    rng = c["h"] - c["l"]
    return br["body_pct"] <= 0.35 and rng <= atr_val * 0.7


def _bulldozer_note(candles: List[Candle], direction: str, n: int = 3) -> str:
    """推土機檢查: 最近 n 支燭有冇打返轉頭 (未破返上一支嘅低/高)"""
    if len(candles) < n:
        return "數據不足"
    window = candles[-n:]
    if direction == "long":
        holding = all(window[i]["l"] >= window[i - 1]["l"] - 1e-6 for i in range(1, len(window)))
        return "🟢 推土機確認 (未破前低，動能持續)" if holding else "⚠️ 動能減弱，留意打樁機反打"
    else:
        holding = all(window[i]["h"] <= window[i - 1]["h"] + 1e-6 for i in range(1, len(window)))
        return "🔴 推土機確認 (未破前高，動能持續)" if holding else "⚠️ 動能減弱，留意打樁機反打"


# ═══════════ 3. 策略一: HTF S/R 二次回測 ═══════════
def strategy1_signals(m3: List[Candle], htf_zones: List[Dict], capital: float) -> Dict:
    """用 1h zones (confluence>=3) 做 HTF 大 S/R，喺 3min 圖度追蹤第 2 次回測"""
    result = {"name": "策略一：HTF S/R 二次回測", "status": "waiting", "note": "", "setup": None}
    major_zones = [z for z in htf_zones if z.get("confluence", 0) >= 3]
    if not major_zones or len(m3) < 10:
        result["note"] = "暫時冇夠強嘅 HTF 大區域 (confluence ≥ 3★)"
        return result

    price = m3[-1]["c"]
    # 揀最接近現價嘅大區域
    zone = min(major_zones, key=lambda z: abs(z["mid"] - price))
    top, bottom, mid = zone["top"], zone["bottom"], zone["mid"]
    dist_pct = abs(price - mid) / price * 100

    # 數返過去 40 支 3min 燭入面，有幾多次觸碰呢個 zone (且反彈離開)
    recent = m3[-40:]
    touches = 0
    in_zone_prev = False
    for c in recent:
        in_zone = c["l"] <= top and c["h"] >= bottom
        if in_zone and not in_zone_prev:
            touches += 1
        in_zone_prev = in_zone

    last = m3[-1]
    now_in_zone = last["l"] <= top and last["h"] >= bottom
    zone_dir = "resistance" if mid > price else "support"

    if dist_pct > 0.6 and not now_in_zone:
        result["status"] = "waiting"
        result["note"] = f"現價距離大{'阻力' if zone_dir=='resistance' else '支持'}區 {mid:.1f} 仲有 {dist_pct:.2f}%，未到切入位"
        result["setup"] = {"zone": zone, "touches": touches}
        return result

    if touches < 2:
        result["status"] = "watch"
        result["note"] = f"價格啱啱到達大{'阻力' if zone_dir=='resistance' else '支持'}區 {bottom:.1f}-{top:.1f} (第 {touches} 次觸碰)，等第 2 次回測先切入"
        result["setup"] = {"zone": zone, "touches": touches}
        return result

    # 第 2 次 (或以上) 觸碰 + 見反應 (wick 拒絕)
    br = I.candle_body_ratio(last)
    rejected = (zone_dir == "resistance" and br["upper_wick_pct"] > 0.3) or \
               (zone_dir == "support" and br["lower_wick_pct"] > 0.3)
    if not rejected:
        result["status"] = "watch"
        result["note"] = f"第 {touches} 次回測大區域中，等出現拒絕訊號 (長影線) 先確認"
        result["setup"] = {"zone": zone, "touches": touches}
        return result

    if zone_dir == "resistance":
        direction, entry = "short", _round(mid - 0.3)
        stop = _round(top + SL_BUFFER)
    else:
        direction, entry = "long", _round(mid + 0.3)
        stop = _round(bottom - SL_BUFFER)

    risk = abs(entry - stop)
    tp_dist = max(TP_MIN, min(TP_MAX, risk * 2))
    target = _round(entry + tp_dist) if direction == "long" else _round(entry - tp_dist)
    rr = round(tp_dist / risk, 2) if risk else None

    result["status"] = "triggered"
    result["note"] = f"✅ 第 {touches} 次回測大{'阻力' if zone_dir=='resistance' else '支持'}區 + 出現拒絕影線 → 可考慮切入"
    result["setup"] = {
        "zone": zone, "touches": touches, "direction": direction,
        "entry": entry, "stop": stop, "target": target, "rr": rr,
        "sizing": sizing.sizing_table(entry, stop, target, capital),
        "bulldozer": _bulldozer_note(m3, direction),
    }
    return result


# ═══════════ 4. 策略二: BOS + 動能突破 ═══════════
def strategy2_signals(m3: List[Candle], capital: float) -> Dict:
    result = {"name": "策略二：BOS + 動能突破", "status": "waiting", "note": "", "setup": None}
    if len(m3) < 30:
        result["note"] = "3min 數據不足"
        return result

    atr_series = I.atr(m3, 14)
    atr_val = atr_series[-1] or 0
    highs_idx, lows_idx = I.swing_points(m3, left=3, right=3)
    if not highs_idx and not lows_idx:
        result["note"] = "未搵到有效嘅 swing high/low 做 BOS 參考"
        return result

    last_swing_h = m3[highs_idx[-1]]["h"] if highs_idx else None
    last_swing_l = m3[lows_idx[-1]]["l"] if lows_idx else None

    # 搵最近一支 BOS 燭: 強力大陽/大陰 + 收市突破 swing high/low
    bos_i = None
    bos_dir = None
    for i in range(len(m3) - 1, max(len(m3) - 8, 0), -1):
        c = m3[i]
        if not _is_strong_candle(c, atr_val):
            continue
        if last_swing_h and c["c"] > last_swing_h and c["c"] > c["o"]:
            bos_i, bos_dir = i, "long"
            break
        if last_swing_l and c["c"] < last_swing_l and c["c"] < c["o"]:
            bos_i, bos_dir = i, "short"
            break

    if bos_i is None:
        result["note"] = "暫時未見 BOS + 強力大陽/大陰燭"
        return result

    bos_candle = m3[bos_i]
    bars_after = len(m3) - 1 - bos_i

    if bars_after == 0:
        result["status"] = "watch"
        result["note"] = f"剛出現 BOS {'升破' if bos_dir=='long' else '跌破'} 強力燭 (${bos_candle['c']:.1f})，等第 2 支同方向燭確認"
        result["setup"] = {"bos_time": bos_candle["t"], "direction": bos_dir}
        return result

    confirm = m3[bos_i + 1]
    same_dir = (confirm["c"] > confirm["o"]) if bos_dir == "long" else (confirm["c"] < confirm["o"])

    if bars_after >= 3:
        result["status"] = "waiting"
        result["note"] = "BOS 燭已經過咗太耐 (>3 支燭)，錯過切入時機，等下一個訊號"
        return result

    if not same_dir:
        result["status"] = "watch"
        result["note"] = "BOS 後第 2 支燭方向唔一致，動能可能減弱，先觀察"
        result["setup"] = {"bos_time": bos_candle["t"], "direction": bos_dir}
        return result

    entry = _round(confirm["c"])
    if bos_dir == "long":
        stop = _round(min(bos_candle["l"], confirm["l"]))
    else:
        stop = _round(max(bos_candle["h"], confirm["h"]))
    risk = abs(entry - stop)
    tp_dist = max(TP_MIN, min(TP_MAX, risk * 2))
    target = _round(entry + tp_dist) if bos_dir == "long" else _round(entry - tp_dist)
    rr = round(tp_dist / risk, 2) if risk else None

    result["status"] = "triggered"
    result["note"] = f"✅ BOS + 動能突破確認，第 {bars_after+1} 支同方向燭 → 可考慮切入"
    result["setup"] = {
        "direction": bos_dir, "entry": entry, "stop": stop, "target": target, "rr": rr,
        "sizing": sizing.sizing_table(entry, stop, target, capital),
        "bulldozer": _bulldozer_note(m3, bos_dir),
    }
    return result


# ═══════════ 5. 策略三: 順勢 + 細燭確認 ═══════════
def strategy3_signals(m3: List[Candle], capital: float) -> Dict:
    result = {"name": "策略三：順勢大燭 + 細燭確認", "status": "waiting", "note": "", "setup": None}
    if len(m3) < 20:
        result["note"] = "3min 數據不足"
        return result

    atr_series = I.atr(m3, 14)
    atr_val = atr_series[-1] or 0

    # 由後至前搵: 大燭 → (1-2支細燭) → 突破燭 嘅組合
    for i in range(len(m3) - 1, max(len(m3) - 10, 0), -1):
        breakout = m3[i]
        if not _is_strong_candle(breakout, atr_val):
            continue
        # 望返突破燭之前有冇 1-2 支細燭
        thin_run = []
        j = i - 1
        while j >= 0 and _is_thin_candle(m3[j], atr_val) and len(thin_run) < 2:
            thin_run.insert(0, m3[j])
            j -= 1
        if not thin_run:
            continue
        prior_big = m3[j] if j >= 0 else None
        if not prior_big or not _is_strong_candle(prior_big, atr_val):
            continue
        # 前面大燭方向要同突破燭方向一致 (順勢延續)
        prior_dir = "long" if prior_big["c"] > prior_big["o"] else "short"
        breakout_dir = "long" if breakout["c"] > breakout["o"] else "short"
        if prior_dir != breakout_dir:
            continue
        # 突破燭要真係突破晒啲細燭嘅 range
        thin_hi = max(c["h"] for c in thin_run)
        thin_lo = min(c["l"] for c in thin_run)
        broke_out = (breakout_dir == "long" and breakout["c"] > thin_hi) or \
                    (breakout_dir == "short" and breakout["c"] < thin_lo)
        if not broke_out:
            continue

        bars_after = len(m3) - 1 - i
        if bars_after > 2:
            continue  # 太耐冇用

        entry = _round(breakout["c"])
        stop = _round(min(c["l"] for c in thin_run + [prior_big])) if breakout_dir == "long" \
            else _round(max(c["h"] for c in thin_run + [prior_big]))
        risk = abs(entry - stop)
        tp_dist = max(TP_MIN, min(TP_MAX, risk * 2))
        target = _round(entry + tp_dist) if breakout_dir == "long" else _round(entry - tp_dist)
        rr = round(tp_dist / risk, 2) if risk else None

        result["status"] = "triggered"
        result["note"] = f"✅ 順勢大燭 + {len(thin_run)} 支細燭整理後突破 → 可考慮切入"
        result["setup"] = {
            "direction": breakout_dir, "entry": entry, "stop": stop, "target": target, "rr": rr,
            "sizing": sizing.sizing_table(entry, stop, target, capital),
            "bulldozer": _bulldozer_note(m3, breakout_dir),
        }
        return result

    # 冇 triggered，睇下有冇 "大燭 + 細燭" 但未突破 (watch)
    last = m3[-1]
    if _is_thin_candle(last, atr_val) and len(m3) >= 2:
        prev = m3[-2]
        if _is_strong_candle(prev, atr_val):
            direction = "long" if prev["c"] > prev["o"] else "short"
            result["status"] = "watch"
            result["note"] = f"出現大燭後細燭整理 ({'升' if direction=='long' else '跌'}勢延續格局)，等突破細燭 range 先切入"
            result["setup"] = {"direction": direction}
            return result

    result["note"] = "暫時未見「大燭 + 細燭整理」組合"
    return result


# ═══════════ 6. 總入口 ═══════════
def scan_micro(symbol: str, capital: float, fetch_1m, fetch_1h_zones) -> Dict:
    """
    fetch_1m: () -> List[Candle]  (1 分鐘 K 線, 由 caller 傳入嚟避免循環 import data_feed)
    fetch_1h_zones: () -> List[Dict]  (1h zones, 用作策略一嘅 HTF 大區域)
    """
    m1 = fetch_1m()
    m3 = resample(m1, 3)
    if len(m3) < 15:
        return {"error": "3分鐘數據不足，請稍後再試", "candle_count": len(m3)}

    htf_zones = fetch_1h_zones()
    atr_series = I.atr(m3, 14)
    price = m3[-1]["c"]

    s1 = strategy1_signals(m3, htf_zones, capital)
    s2 = strategy2_signals(m3, capital)
    s3 = strategy3_signals(m3, capital)

    any_triggered = any(s["status"] == "triggered" for s in (s1, s2, s3))
    any_watch = any(s["status"] == "watch" for s in (s1, s2, s3))

    chart = [{"t": int(c["t"]), "o": round(c["o"], 2), "h": round(c["h"], 2),
              "l": round(c["l"], 2), "c": round(c["c"], 2), "v": c.get("v", 0)}
             for c in m3[-120:]]

    return {
        "symbol": symbol,
        "interval": "3m",
        "price": round(price, 2),
        "atr": round(atr_series[-1] or 0, 2),
        "candle_count": len(m3),
        "chart": chart,
        "strategies": [s1, s2, s3],
        "any_triggered": any_triggered,
        "any_watch": any_watch,
        "htf_zone_count": len(htf_zones),
    }
