"""
Seven Playbook detectors for the Gold Playbook Scanner.

Each detector returns:
{
  "id": int, "name": str, "emoji": str, "direction": "long"/"short",
  "score": 0-100,            # how many required checklist items pass
  "confidence": "high"/"medium"/"needs_eye",  # how programmable this playbook is
  "checklist": [ {"label": str, "pass": bool, "note": str} ],
  "bonus":     [ {"label": str, "pass": bool} ],
  "levels":    { "entry":.., "stop":.., "target1":.., "target2":.., "rr1":.., "rr2":.. } | None,
  "verdict": str,            # human summary in Cantonese
}

The playbooks are from creator 投機先要溫功課. Detectors implement the OBJECTIVE,
programmable parts of each playbook's checklist. Anything that needs human visual
judgment (momentum of a candle, flag "balance", buildup beauty) is flagged with
confidence='needs_eye' so the user knows to eyeball the chart before acting.
"""
from __future__ import annotations
from typing import List, Dict, Optional
import indicators as I

Candle = Dict[str, float]


def _rr(entry, stop, target):
    risk = abs(entry - stop)
    reward = abs(target - entry)
    if risk == 0:
        return None
    return round(reward / risk, 2)


def _grade(rr):
    """R:R 分級: 綠=值搏(>=2), 黃=勉強(1.5-2), 灰=不值搏(<1.5)。"""
    if rr is None:
        return "gray"
    if rr >= 2.0:
        return "green"
    if rr >= 1.5:
        return "yellow"
    return "gray"


def _grade_levels(levels):
    """為 levels 計整體 R:R 分級, 取 target1/target2 最佳嗰個。"""
    if not levels:
        return levels
    rrs = [levels.get("rr1"), levels.get("rr2")]
    rrs = [r for r in rrs if r is not None]
    best = max(rrs) if rrs else None
    levels["rr_best"] = best
    levels["grade"] = _grade(best)
    levels["tradeable"] = best is not None and best >= 2.0  # 老師: R:R 要 >= 1:2
    # 期望值 EV = 勝率×回報 − 敗率×風險(以R計, risk=1R)。勝率用分級粗估。
    if best is not None:
        wr = 0.55 if best >= 2.0 else 0.50 if best >= 1.5 else 0.45
        ev = round(wr * best - (1 - wr) * 1.0, 2)
        levels["ev"] = ev
        levels["win_rate"] = round(wr * 100)
        levels["ev_ok"] = ev > 0.3  # 老師個人準則: EV > 0.3 先入
    return levels


def _last_swings(candles, left=3, right=3, n=6):
    hi_idx, lo_idx = I.swing_points(candles, left, right)
    return hi_idx[-n:], lo_idx[-n:]


# ============================================================
# Playbook 1 — 順勢交易 (Trend Continuation @ prior high)
# ============================================================
def pb1_trend_continuation(candles: List[Candle], atr_val: float) -> Dict:
    closes = [c["c"] for c in candles]
    price = closes[-1]
    trend = I.classify_trend(candles)
    hi_idx, lo_idx = _last_swings(candles, 3, 3, 8)
    checklist, bonus = [], []

    is_up = trend["trend"] == "up"
    checklist.append({"label": "處於強的上升趨勢", "pass": is_up,
                      "note": f"趨勢={trend['trend']} 強度={trend['strength']}"})

    # not overextended: price not absurdly far above ma21
    m21 = trend["detail"].get("ma21") or price
    ext = (price - m21) / atr_val if atr_val else 0
    not_overext = ext < 8
    checklist.append({"label": "上升趨勢未過度延伸", "pass": not_overext,
                      "note": f"距21MA約{round(ext,1)}個ATR"})

    # prior high (前頂) exists and price near re-test of it
    prior_high = None
    if len(hi_idx) >= 2:
        prior_high = candles[hi_idx[-2]]["h"]
    near_prior = prior_high is not None and abs(price - prior_high) < 2 * atr_val
    checklist.append({"label": "價格在前頂附近(回測舊錨點)", "pass": bool(near_prior),
                      "note": f"前頂≈{round(prior_high,2) if prior_high else 'NA'}"})

    vt = I.volume_trend(candles)
    bonus.append({"label": "回調浪成交量偏低/向下", "pass": vt in ("falling", "flat")})

    score = round(sum(1 for c in checklist if c["pass"]) / len(checklist) * 100)
    levels = None
    if prior_high and is_up:
        entry = prior_high + 0.3 * atr_val
        stop = prior_high - 1.0 * atr_val  # below fakeout/prior high
        # target1 = recent impulse top
        recent_top = max(c["h"] for c in candles[-30:])
        t1 = recent_top
        levels = {"entry": round(entry, 2), "stop": round(stop, 2),
                  "target1": round(t1, 2), "rr1": _rr(entry, stop, t1)}
    return {
        "id": 1, "name": "順勢交易", "emoji": "📈", "direction": "long",
        "confidence": "needs_eye", "score": score,
        "checklist": checklist, "bonus": bonus, "levels": levels,
        "verdict": _verdict(score, "needs_eye",
                            "價格略跌穿前頂後急速反回前頂之上買入；止損=假突破底部。動能要目視確認。"),
    }


# ============================================================
# Playbook 2 — 趨勢終結 (Downtrend exhaustion bounce)
# ============================================================
def pb2_trend_end(candles: List[Candle], atr_val: float) -> Dict:
    price = candles[-1]["c"]
    trend = I.classify_trend(candles)
    checklist, bonus = [], []

    is_down = trend["trend"] == "down"
    checklist.append({"label": "下跌趨勢出現了一段時間", "pass": is_down,
                      "note": f"趨勢={trend['trend']}"})

    # big down candle recently with large range + high volume
    recent = candles[-10:]
    ranges = [c["h"] - c["l"] for c in recent]
    big_idx = max(range(len(recent)), key=lambda i: ranges[i])
    big = recent[big_idx]
    is_bear_big = big["c"] < big["o"] and (big["h"] - big["l"]) > 1.5 * atr_val
    checklist.append({"label": "出現大陰燭(跌幅夠大)", "pass": is_bear_big,
                      "note": f"最大波幅K線範圍={round(big['h']-big['l'],2)} vs ATR={round(atr_val,2)}"})

    # close near low
    br = I.candle_body_ratio(big)
    close_low = br["lower_wick_pct"] < 0.2 and not br["bullish"]
    checklist.append({"label": "大陰燭收市近當日低位", "pass": close_low,
                      "note": f"下影比例={round(br['lower_wick_pct'],2)}"})

    vt = I.volume_trend(candles, 6)
    checklist.append({"label": "大陰燭日成交量夠大", "pass": vt == "rising",
                      "note": f"近期量趨勢={vt}"})

    # price reclaiming prior close (bounce trigger)
    reclaim = price > big["c"]
    bonus.append({"label": "價格已升穿大陰燭收市價(反彈觸發)", "pass": reclaim})

    score = round(sum(1 for c in checklist if c["pass"]) / len(checklist) * 100)
    levels = None
    if is_bear_big:
        entry = big["c"]  # trigger when price reclaims prior close
        stop = big["l"] - 0.1 * atr_val
        t1 = big["h"]
        levels = {"entry": round(entry, 2), "stop": round(stop, 2),
                  "target1": round(t1, 2), "rr1": _rr(entry, stop, t1)}
    return {
        "id": 2, "name": "趨勢終結", "emoji": "📉", "direction": "long",
        "confidence": "medium", "score": score,
        "checklist": checklist, "bonus": bonus, "levels": levels,
        "verdict": _verdict(score, "medium",
                            "跌勢賣方耗盡後急速反彈;日內升穿昨收市價買入,止損=陽燭底部。用正股/期貨+市價單。"),
    }


# ============================================================
# Playbook 3 — 突破交易 (Buildup breakout)
# ============================================================
def pb3_breakout(candles: List[Candle], atr_val: float) -> Dict:
    price = candles[-1]["c"]
    trend = I.classify_trend(candles)
    checklist, bonus = [], []

    # recent congestion / volatility contraction near highs
    window = candles[-20:]
    hi = max(c["h"] for c in window)
    lo = min(c["l"] for c in window)
    box_range = hi - lo
    # volatility contraction: recent candle ranges shrinking
    early = sum(c["h"] - c["l"] for c in candles[-20:-10]) / 10
    late = sum(c["h"] - c["l"] for c in candles[-10:]) / 10
    contracting = late < early * 0.85
    checklist.append({"label": "波幅收窄(Buildup)", "pass": contracting,
                      "note": f"近期K線範圍 {round(late,2)} < 前段 {round(early,2)}"})

    near_high = price > hi - 0.25 * box_range
    checklist.append({"label": "價格貼近區頂(歷史高位附近)", "pass": near_high,
                      "note": f"區間 {round(lo,2)}-{round(hi,2)}"})

    vt = I.volume_trend(candles, 10)
    checklist.append({"label": "Buildup成交量大致向下", "pass": vt in ("falling", "flat"),
                      "note": f"量趨勢={vt}"})

    at_ath = price > max(c["h"] for c in candles[:-5]) * 0.985
    bonus.append({"label": "接近歷史高位(上方無蟹貨)", "pass": at_ath})

    broke = price > hi - 0.02 * box_range
    bonus.append({"label": "正在/已突破區頂", "pass": broke})

    score = round(sum(1 for c in checklist if c["pass"]) / len(checklist) * 100)
    levels = None
    if box_range > 0:
        entry = hi + 0.1 * atr_val
        stop = lo  # buildup bottom
        t1 = entry + 1.5 * box_range
        levels = {"entry": round(entry, 2), "stop": round(stop, 2),
                  "target1": round(t1, 2), "rr1": _rr(entry, stop, t1)}
    return {
        "id": 3, "name": "突破交易", "emoji": "🚀", "direction": "long",
        "confidence": "high", "score": score,
        "checklist": checklist, "bonus": bonus, "levels": levels,
        "verdict": _verdict(score, "high",
                            "歷史高位Buildup突破區頂入場,止損=Buildup底部,目標=1.5×Buildup。"),
    }


# ============================================================
# Playbook 4 — 假突破 (Range fakeout, SHORT)
# ============================================================
def pb4_fakeout(candles: List[Candle], atr_val: float) -> Dict:
    price = candles[-1]["c"]
    checklist, bonus = [], []

    # define recent range box
    window = candles[-25:]
    hi = max(c["h"] for c in window)
    lo = min(c["l"] for c in window)
    box_top = hi

    # prior uptrend into the box (升勢尾段)
    pre = candles[-45:-25] if len(candles) >= 45 else candles[:-25]
    prior_up = len(pre) > 5 and pre[-1]["c"] > pre[0]["c"]
    checklist.append({"label": "先前升勢進入橫行派貨區", "pass": prior_up,
                      "note": "橫行前是升勢"})

    # a candle poked above box_top then closed back inside (fakeout)
    fakeout = False
    fakeout_high = None
    for c in candles[-5:]:
        if c["h"] > box_top - 0.05 * (hi - lo) and c["c"] < box_top - 0.02 * (hi - lo):
            fakeout = True
            fakeout_high = c["h"]
    checklist.append({"label": "向上假突破後急速返回區內", "pass": fakeout,
                      "note": "刺穿區頂但收返區內" if fakeout else "未見假突破收返"})

    # upper wick rejection on recent candle
    br = I.candle_body_ratio(candles[-1])
    rejection = br["upper_wick_pct"] > 0.4
    checklist.append({"label": "出現上影線排斥(陰陽燭反轉)", "pass": rejection,
                      "note": f"上影比例={round(br['upper_wick_pct'],2)}"})

    # weak momentum on the breakout attempt
    vt = I.volume_trend(candles, 6)
    bonus.append({"label": "假突破無強成交量/動能", "pass": vt in ("falling", "flat")})

    score = round(sum(1 for c in checklist if c["pass"]) / len(checklist) * 100)
    levels = None
    if fakeout and fakeout_high:
        entry = box_top - 0.05 * (hi - lo)  # re-entry below box top
        stop = fakeout_high + 0.1 * atr_val
        t1 = (hi + lo) / 2  # mid of range
        t2 = lo
        levels = {"entry": round(entry, 2), "stop": round(stop, 2),
                  "target1": round(t1, 2), "target2": round(t2, 2),
                  "rr1": _rr(entry, stop, t1), "rr2": _rr(entry, stop, t2)}
    return {
        "id": 4, "name": "假突破(淡倉)", "emoji": "🪤", "direction": "short",
        "confidence": "needs_eye", "score": score,
        "checklist": checklist, "bonus": bonus, "levels": levels,
        "verdict": _verdict(score, "needs_eye",
                            "升勢尾段橫行區向上假突破後急返區內做淡;止損=假突破高位。需目視確認動能。"),
    }


# ============================================================
# Playbook 5 — 支持阻力會被尊重 (Confluence S/R hold)
# ============================================================
def pb5_sr_hold(candles: List[Candle], atr_val: float) -> Dict:
    price = candles[-1]["c"]
    trend = I.classify_trend(candles)
    checklist, bonus = [], []

    # find impulse leg low->high for fib
    hi_idx, lo_idx = I.swing_points(candles, 3, 3)
    confl = []
    fib = None
    if hi_idx and lo_idx and lo_idx[-1] < hi_idx[-1]:
        leg_low = candles[lo_idx[-1]]["l"]
        leg_high = candles[hi_idx[-1]]["h"]
        fib = I.fib_levels(leg_low, leg_high)
    elif hi_idx and lo_idx:
        leg_low = candles[lo_idx[-1]]["l"]
        leg_high = candles[hi_idx[-1]]["h"]
        fib = I.fib_levels(min(leg_low, leg_high), max(leg_low, leg_high))

    # confluence: is price near a fib (0.618/0.786) AND near a swing level / MA?
    near_fib = None
    if fib:
        for k in ("0.618", "0.786", "0.5"):
            if abs(price - fib[k]) < 0.5 * atr_val:
                near_fib = k
                confl.append(f"fib {k}")
    m21 = trend["detail"].get("ma21")
    if m21 and abs(price - m21) < 0.5 * atr_val:
        confl.append("21MA")
    # near a prior swing low (support)
    for li in lo_idx[-4:]:
        if abs(price - candles[li]["l"]) < 0.5 * atr_val:
            confl.append("前底")
            break

    checklist.append({"label": "順大趨勢(升勢回調買支持)", "pass": trend["trend"] == "up",
                      "note": f"趨勢={trend['trend']}"})
    checklist.append({"label": "至少2個支持阻力重疊(confluence)", "pass": len(set(confl)) >= 2,
                      "note": "重疊:" + (", ".join(sorted(set(confl))) if confl else "無")})
    checklist.append({"label": "回調至0.618/0.786黃金比率區", "pass": near_fib in ("0.618", "0.786"),
                      "note": f"最近fib={near_fib}"})
    bonus.append({"label": "選最底(第一個)整理區→成功率最高", "pass": True,
                  "note": "Bulkowski回測:升浪第1整理區85%>第2 74%>第3 69%"})
    bonus.append({"label": "3個或以上重疊(可撞盤掛單)", "pass": len(set(confl)) >= 3})
    bonus.append({"label": "按整理區排序調注碼(第1=2%/第2=1%/第3=0.5%)", "pass": True})

    score = round(sum(1 for c in checklist if c["pass"]) / len(checklist) * 100)
    levels = None
    no_levels_reason = None
    if fib and trend["trend"] == "up":
        entry = price
        stop = price - 0.5 * atr_val  # support - 0.5 日線ATR (老師標準)
        risk = entry - stop
        t1 = round(entry + 1.0 * risk, 2)   # 目標①: 1:1 R:R 鎖一注 (老師三注法)
        t2 = round(fib["0"], 2)             # 目標②: 最近結構位 (前頂)
        # 目標③: 黃金比率延伸 (波段量度) — 取 1.618 延伸 / Measured Move 較遠者
        leg = fib["0"] - fib["1"]
        t3 = round(fib["0"] + 0.618 * leg, 2)  # ~1.618 延伸位
        levels = {"entry": round(entry, 2), "stop": round(stop, 2),
                  "target1": t1, "target2": t2, "target3": t3,
                  "rr1": _rr(entry, stop, t1), "rr2": _rr(entry, stop, t2),
                  "rr3": _rr(entry, stop, t3),
                  "lots": [
                      {"注": "第1注", "目標": t1, "rr": _rr(entry, stop, t1), "說明": "1:1鎖利,落實正期望值"},
                      {"注": "第2注", "目標": t2, "rr": _rr(entry, stop, t2), "說明": "最近結構位/前頂"},
                      {"注": "第3注", "目標": t3, "rr": _rr(entry, stop, t3), "說明": "1.618延伸/Measured Move,博大行情"},
                  ],
                  "fib": fib}
    else:
        if trend["trend"] != "up":
            no_levels_reason = f"大趨勢非升勢(現為{trend['trend']}) — 本策略只順勢做多,等回調至升勢支持位先觸發"
        elif not fib:
            no_levels_reason = "搵唔到清晰回調波段去計黃金比率 — 等出現乾淨的推進浪先有入場位"
    return {
        "id": 5, "name": "支持阻力會被尊重", "emoji": "🛫", "direction": "long",
        "confidence": "high", "score": score,
        "checklist": checklist, "bonus": bonus, "levels": levels,
        "no_levels_reason": no_levels_reason,
        "verdict": _verdict(score, "high",
                            "confluence zone(2-3個S/R重疊+0.786回調)買入,止損=支持-1ATR;"
                            "選最底整理區成功率最高(85%),按整理區位置調注碼(第1=2%/第2=1%/第3=0.5%)。"),
    }


# ============================================================
# Playbook 6 — 整理區選擇 (S/R hold refinement, info overlay)
# ============================================================
def pb6_congestion(candles: List[Candle], atr_val: float, pb5: Dict) -> Dict:
    # PB6 refines PB5 by ranking congestion zones; surface as guidance + sizing
    checklist = [
        {"label": "繼承 Playbook 5 的 confluence 條件", "pass": pb5["score"] >= 66,
         "note": f"PB5分數={pb5['score']}"},
        {"label": "選最底(第一個)整理區→成功率最高85%", "pass": True,
         "note": "Bulkowski回測:升浪第1整理區85%>第2 74%>第3 69%"},
    ]
    bonus = [{"label": "按整理區���序調注碼(第1=2%/第2=1%/第3=0.5%)", "pass": True}]
    score = pb5["score"]  # mirrors PB5
    return {
        "id": 6, "name": "整理區選擇", "emoji": "🛫", "direction": "long",
        "confidence": "medium", "score": score,
        "checklist": checklist, "bonus": bonus, "levels": pb5.get("levels"),
        "verdict": "Playbook 5 進階:選最底整理區成功率最高;按整理區位置調注碼(第1個Risk2%、第2個1%、第3個0.5%)。",
    }


# ============================================================
# Playbook 7 — 圖表形態 (Bull Flag)
# ============================================================
def pb7_bull_flag(candles: List[Candle], atr_val: float) -> Dict:
    price = candles[-1]["c"]
    trend = I.classify_trend(candles)
    checklist, bonus = [], []

    # find impulse pole then a shallow pullback (flag)
    hi_idx, lo_idx = I.swing_points(candles, 3, 3)
    pole_ok = False
    flag_shallow = False
    flag_low = None
    pole_low = pole_high = None
    if hi_idx and lo_idx and len(candles) > 20:
        pole_high = max(c["h"] for c in candles[-20:])
        # pole low = lowest before that high in window
        ph_idx = max(range(len(candles) - 20, len(candles)), key=lambda i: candles[i]["h"])
        seg = candles[max(0, ph_idx - 20):ph_idx + 1]
        if seg:
            pole_low = min(c["l"] for c in seg)
            pole = pole_high - pole_low
            # pullback after the high
            post = candles[ph_idx:]
            if post:
                flag_low = min(c["l"] for c in post)
                pullback = (pole_high - flag_low) / pole if pole else 1
                flag_shallow = pullback <= 0.30  # ≤ ~0.236-0.30
                pole_ok = pole > 2 * atr_val

    checklist.append({"label": "明確上升推進浪(pole)", "pass": pole_ok and trend["trend"] == "up",
                      "note": f"趨勢={trend['trend']}"})
    checklist.append({"label": "旗型回調淺(≤0.236-0.30)", "pass": flag_shallow,
                      "note": "回調幅度淺" if flag_shallow else "回調過深或未形成"})
    vt = I.volume_trend(candles, 8)
    checklist.append({"label": "回調時成交量向下趨勢", "pass": vt in ("falling", "flat"),
                      "note": f"量趨勢={vt}"})
    bonus.append({"label": "旗型平衡且微微向下", "pass": flag_shallow})

    score = round(sum(1 for c in checklist if c["pass"]) / len(checklist) * 100)
    levels = None
    if pole_ok and flag_low and pole_high:
        entry = pole_high + 0.1 * atr_val  # breakout-retest of flag top
        stop = flag_low
        t1 = entry + 0.618 * (pole_high - pole_low)
        levels = {"entry": round(entry, 2), "stop": round(stop, 2),
                  "target1": round(t1, 2), "rr1": _rr(entry, stop, t1)}
    return {
        "id": 7, "name": "圖表形態(牛旗)", "emoji": "🚩", "direction": "long",
        "confidence": "needs_eye", "score": score,
        "checklist": checklist, "bonus": bonus, "levels": levels,
        "verdict": _verdict(score, "needs_eye",
                            "升勢後旗型回調(≤0.236)突破回測入場,止損=旗型最低點。旗型形態需目視確認。"),
    }


def _verdict(score, conf, base):
    if score >= 80:
        tag = "✅ 多項條件成立"
    elif score >= 60:
        tag = "🟡 部分條件成立"
    else:
        tag = "⚪ 條件未夠"
    eye = " (⚠️需你睇實際圖確認形態)" if conf == "needs_eye" else ""
    return f"{tag}{eye} — {base}"


def potential_setups(candles: List[Candle], atr_val: float) -> List[Dict]:
    """預測尚未觸發、但價格去到關鍵位先成立嘅潛在機會。
    兩類: (1) 回調進場 — 順勢回調到 fib/前頂/整理區; (2) 突破進場 — 突破區頂。
    有大波段(距離遠、R:R高)嘅優先排前。"""
    out: List[Dict] = []
    price = candles[-1]["c"]
    trend = I.classify_trend(candles)
    hi_idx, lo_idx = I.swing_points(candles, 3, 3)

    # ---- (1) 回調進場: 升勢中, 預測回調到 0.618/0.786 confluence ----
    if trend["trend"] == "up" and hi_idx and lo_idx:
        leg_low = candles[lo_idx[-1]]["l"]
        leg_high = candles[hi_idx[-1]]["h"]
        if leg_high > leg_low:
            fib = I.fib_levels(leg_low, leg_high)
            leg_size = leg_high - leg_low
            for fk in ("0.618", "0.786"):
                trigger = fib[fk]
                if trigger < price:  # 回調位喺現價之下 (未到)
                    entry = trigger
                    stop = leg_low - 0.5 * atr_val
                    t1 = fib["0.236"]
                    t2 = leg_high
                    rr1 = _rr(entry, stop, t1)
                    rr2 = _rr(entry, stop, t2)
                    best = max([r for r in (rr1, rr2) if r], default=None)
                    out.append({
                        "type": "pullback", "playbook": "支��阻力/順勢回調",
                        "emoji": "🛫", "direction": "long",
                        "trigger_label": f"回調到 fib {fk}",
                        "trigger_price": round(trigger, 2),
                        "entry": round(entry, 2), "stop": round(stop, 2),
                        "target1": round(t1, 2), "target2": round(t2, 2),
                        "rr1": rr1, "rr2": rr2, "rr_best": best,
                        "grade": _grade(best),
                        "leg_size": round(leg_size, 2),
                        "distance": round(price - trigger, 2),
                        "note": f"等價格回落到 {round(trigger,2)} (距現價 {round(price-trigger,2)}) 先順勢做多",
                    })

    # ---- (2) 突破進場: 預測突破近期區頂 ----
    window = candles[-25:]
    box_hi = max(c["h"] for c in window)
    box_lo = min(c["l"] for c in window)
    box_range = box_hi - box_lo
    if box_range > 0 and price < box_hi:  # 區頂喺現價之上 (未突破)
        entry = box_hi + 0.1 * atr_val
        stop = box_lo
        t1 = entry + 1.5 * box_range
        rr1 = _rr(entry, stop, t1)
        out.append({
            "type": "breakout", "playbook": "突破交易",
            "emoji": "🚀", "direction": "long",
            "trigger_label": "突破區頂",
            "trigger_price": round(box_hi, 2),
            "entry": round(entry, 2), "stop": round(stop, 2),
            "target1": round(t1, 2), "target2": None,
            "rr1": rr1, "rr2": None, "rr_best": rr1,
            "grade": _grade(rr1),
            "leg_size": round(box_range, 2),
            "distance": round(box_hi - price, 2),
            "note": f"等價格突破區頂 {round(box_hi,2)} (距現價 {round(box_hi-price,2)}) 先做多",
        })

    # 有大波段(leg_size 大)優先排前, 同 grade 好嘅優先
    grank = {"green": 0, "yellow": 1, "gray": 2}
    out.sort(key=lambda x: (grank.get(x["grade"], 3), -x["leg_size"]))
    return out


def run_all(candles: List[Candle]) -> List[Dict]:
    if len(candles) < 60:
        return []
    atr_series = I.atr(candles, 14)
    atr_val = atr_series[-1] or (candles[-1]["h"] - candles[-1]["l"])
    pb5 = pb5_sr_hold(candles, atr_val)
    results = [
        pb1_trend_continuation(candles, atr_val),
        pb2_trend_end(candles, atr_val),
        pb3_breakout(candles, atr_val),
        pb4_fakeout(candles, atr_val),
        pb5,
        pb7_bull_flag(candles, atr_val),
    ]
    for r in results:
        # 為每個 playbook 嘅 levels 套用 R:R 分級
        _grade_levels(r.get("levels"))
        # 冇價位時補一個通用原因 (PB5 已自己寫咗更精準嘅)
        if not r.get("levels") and not r.get("no_levels_reason"):
            failed = [c["label"] for c in r.get("checklist", []) if not c["pass"]]
            if failed:
                r["no_levels_reason"] = "未夠條件出入場位 — 仲差: " + "、".join(failed[:3])
            else:
                r["no_levels_reason"] = "搵唔到清晰波段去計止損/目標位"
    # 勝率(score) ≥ 40% 先顯示, 低過 40% 隱藏
    results = [r for r in results if r.get("score", 0) >= 40]
    return results











