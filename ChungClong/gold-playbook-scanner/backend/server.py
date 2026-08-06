"""Gold Playbook Scanner — Flask API + static frontend server.

2026-07 重構: 由「逐個 playbook 評分」轉為「由上而下的關鍵區域分析」。
- 主力時框: 1h / 4h / 1d (由上而下)
- 核心輸出: zones (關鍵區域 + 被拒/突破兩個行動方案)
- 保留: 舊 scan / playbook 系統 (做參考)
"""
from __future__ import annotations
import os, json, traceback
from typing import Dict
from flask import Flask, jsonify, request, send_from_directory

import data_feed, playbooks, sizing, indicators as I
import zones as Z
import micro_scalp as M

app = Flask(__name__, static_folder=None)
FRONTEND = os.path.join(os.path.dirname(__file__), "..", "frontend")


@app.route("/")
def index():
    return send_from_directory(FRONTEND, "index.html")


@app.route("/<path:p>")
def static_files(p):
    return send_from_directory(FRONTEND, p)


# ── 舊版 API: 單一時框 playbook 掃描 (保留做參考) ─────────────────
@app.route("/api/scan")
def scan():
    symbol = request.args.get("symbol", "XAUUSD")
    interval = request.args.get("interval", "1h")
    capital = float(request.args.get("capital", 10000))
    try:
        candles = data_feed.fetch(symbol, interval)
        if len(candles) < 60:
            return jsonify({"error": "not enough data"}), 400
        results = playbooks.run_all(candles)
        for r in results:
            lv = r.get("levels")
            if lv and lv.get("entry") and lv.get("stop"):
                r["sizing"] = sizing.sizing_table(
                    lv["entry"], lv["stop"], lv.get("target1"), capital)
        results.sort(key=lambda x: x["score"], reverse=True)
        atr_series = I.atr(candles, 14)
        meta = data_feed.meta_price(symbol)
        trend = I.classify_trend(candles)
        chart = [{"t": c["t"], "o": round(c["o"], 2), "h": round(c["h"], 2),
                  "l": round(c["l"], 2), "c": round(c["c"], 2)}
                 for c in candles[-500:]]
        return jsonify({
            "symbol": symbol, "interval": interval, "capital": capital,
            "meta": meta, "trend": trend,
            "atr": round(atr_series[-1] or 0, 2),
            "candle_count": len(candles),
            "last_close": round(candles[-1]["c"], 2),
            "results": results,
            "chart": chart,
        })
    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route("/api/health")
def health():
    return jsonify({"ok": True})


# ── 主力 API: 整體區域偵測 (1h / 4h / 1d) ────────────────────────
ALL_INTERVALS = ["1h", "4h", "1d"]     # 由上而下: 先睇日線，再 4H，再 1H


@app.route("/api/scan_all")
def scan_all():
    """
    一次掃晒 3 個時框 (1h / 4h / 1d)，返回:
    - 每時框: trend, atr, last_close, zones (關鍵區域 + 行動方案)
    - today_plan: 今日交易計劃 (大方向 + 首選入場 + 避開位)
    - 保留: playbook results (做參考, 唔係主角)
    """
    symbol = request.args.get("symbol", "XAUUSD")
    capital = float(request.args.get("capital", 10000))
    meta = data_feed.meta_price(symbol)
    frames = []
    h1_candles = None
    h1_zones = None

    for interval in ALL_INTERVALS:
        row = {"interval": interval}
        try:
            candles = data_feed.fetch(symbol, interval)
            if len(candles) < 60:
                row["error"] = "數據不足"
                frames.append(row)
                continue

            trend = I.classify_trend(candles)
            atr_series = I.atr(candles, 14)
            atr_val = round(atr_series[-1] or 0, 2)
            rsi_series = I.rsi(candles, 14)
            rsi_val = rsi_series[-1] if rsi_series and rsi_series[-1] is not None else None
            rsi_div = I.rsi_divergence(candles, rsi_series)

            # ── 核心: 關鍵區域偵測 + 行動方案 ──
            zone_list = Z.detect_zones(candles, interval)
            for z in zone_list:
                Z.compute_zone_actions(z, candles, capital, trend)
            if interval == "1h":
                h1_candles, h1_zones = candles, zone_list

            # ── 保留: playbook 結果 (參考用) ──
            results = playbooks.run_all(candles)
            for r in results:
                lv = r.get("levels")
                if lv and lv.get("entry") and lv.get("stop"):
                    r["sizing"] = sizing.sizing_table(
                        lv["entry"], lv["stop"], lv.get("target1"), capital)
            ready = [r for r in results if r.get("score", 0) > 0]
            ready.sort(key=lambda x: x["score"], reverse=True)

            # 該時框 K 線 (detail 切換用)
            chart_cs = [{"t": int(c["t"]), "o": c["o"], "h": c["h"],
                         "l": c["l"], "c": c["c"], "v": c.get("v", 0)}
                        for c in candles[-300:]]
            # 該時框 RSI 序列 (chart 用)
            rsi_chart = [round(r, 1) if r is not None else None for r in rsi_series[-300:]]

            row.update({
                "trend": trend,
                "atr": atr_val,
                "rsi": rsi_val,
                "rsi_div": rsi_div,
                "last_close": round(candles[-1]["c"], 2),
                "zones": zone_list,
                "zone_count": len(zone_list),
                "ready": ready,
                "ready_count": len(ready),
                "chart": chart_cs,
                "rsi_chart": rsi_chart,
            })
        except Exception as e:
            traceback.print_exc()
            row["error"] = str(e)
        frames.append(row)

    # ── 今日交易計劃 ──
    plan = Z.today_plan(frames, meta)

    # ── 每日動態劇本 (A/B/C) ──
    scenarios = Z.daily_scenarios(frames, meta, capital)

    total_zones = sum(f.get("zone_count", 0) for f in frames)
    micro_alert = _micro_precursor(h1_candles, h1_zones)
    return jsonify({
        "symbol": symbol, "capital": capital, "meta": meta,
        "intervals": ALL_INTERVALS,
        "frames": frames,
        "total_zones": total_zones,
        "today_plan": plan,
        "daily_scenarios": scenarios,
        "micro_alert": micro_alert,
    })


@app.route("/api/usage")
def api_usage():
    return jsonify(data_feed.usage())


# ── 微交易 precursor 監察 (用返 1h 已有數據，唔額外耗 API quota) ──────
def _micro_precursor(h1_candles, h1_zones) -> Dict:
    if not h1_candles or len(h1_candles) < 20:
        return {"ready": False, "reasons": []}
    price = h1_candles[-1]["c"]
    reasons = []

    major = [z for z in (h1_zones or []) if z.get("confluence", 0) >= 3]
    if major:
        nearest = min(major, key=lambda z: abs(z["mid"] - price))
        dist_pct = abs(price - nearest["mid"]) / price * 100
        if dist_pct <= 0.5:
            kind = "阻力" if nearest["mid"] > price else "支持"
            reasons.append(f"🎯 現價接近 1H 大{kind}區 {nearest['mid']} (僅 {dist_pct:.2f}%) → 適合開「策略一」追蹤")

    atr_series = I.atr(h1_candles, 14)
    atr_val = atr_series[-1] or 0
    highs_idx, lows_idx = I.swing_points(h1_candles, left=3, right=3)
    last_h = h1_candles[highs_idx[-1]]["h"] if highs_idx else None
    last_l = h1_candles[lows_idx[-1]]["l"] if lows_idx else None
    for c in h1_candles[-3:]:
        br = I.candle_body_ratio(c)
        rng = c["h"] - c["l"]
        strong = br["body_pct"] >= 0.55 and atr_val and rng >= atr_val * 1.1
        if strong and last_h and c["c"] > last_h and c["c"] > c["o"]:
            reasons.append(f"🚀 1H 剛出現 BOS 升破 + 強力大陽燭 → 適合開「策略二/三」追蹤")
            break
        if strong and last_l and c["c"] < last_l and c["c"] < c["o"]:
            reasons.append(f"🔻 1H 剛出現 BOS 跌破 + 強力大陰燭 → 適合開「策略二/三」追蹤")
            break

    return {"ready": len(reasons) > 0, "reasons": reasons}


# ── 微交易 API: 3 分鐘超短線 3 個策略 (獨立於主力區域分析) ──────────
@app.route("/api/micro_scan")
def micro_scan():
    symbol = request.args.get("symbol", "XAUUSD")
    capital = float(request.args.get("capital", 10000))
    try:
        def _fetch_1m():
            return data_feed.fetch(symbol, "1m")

        def _fetch_1h_zones():
            c = data_feed.fetch(symbol, "1h")
            if len(c) < 60:
                return []
            zl = Z.detect_zones(c, "1h")
            return zl

        result = M.scan_micro(symbol, capital, _fetch_1m, _fetch_1h_zones)
        return jsonify(result)
    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    import os as _os
    port = int(_os.environ.get("PORT", 7860))
    app.run(host="0.0.0.0", port=port, debug=False)
