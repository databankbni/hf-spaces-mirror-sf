#!/usr/bin/env python3
"""replay_signals.py — replay Trade Copilot alerts against historical 1m candles.

Usage:
  python3 replay_signals.py alerts.csv                # full run (network: BingX public API)
  python3 replay_signals.py --selftest                # no network; validates outcome logic

Outputs: replay_results.csv + signal_report.md

Per alert, two scenarios:
  S1 "as-alerted"   : limit entry at alert price (must fill within 12h), TP=TP1, SL=SL
  S2 "utkarsh-style": market entry at first candle after alert, TP=TP2,  SL=SL
Conservative: TP and SL touched in same candle => LOSS. 7-day cap => EXPIRED (records final R).
Fees/slippage on S2: 0.05% taker x2 + 0.05% adverse slip. MFE/MAE measured in R (1R=|entry-SL|).
Lateness Index LI = (mkt-entry)/(tp1-entry) signed by direction.
Stdlib only; candle cache in ./cache/ so reruns are free.
"""
import csv, json, math, os, sys, time, urllib.request, urllib.parse, datetime

BASE = "https://open-api.bingx.com/openApi/swap/v3/quote/klines"
CACHE = "cache"
FEE = 0.0005          # taker per side
SLIP = 0.0005         # adverse slippage on market entry
CAP_DAYS = 7
FILL_WINDOW_H = 12    # S1 limit-fill window

# ── data access ───────────────────────────────────────────────────────────
def fetch_klines(symbol, start_ms, end_ms, interval="1m"):
    """Paginated forward fetch, cached per (symbol,start,end)."""
    os.makedirs(CACHE, exist_ok=True)
    key = f"{CACHE}/{symbol}_{interval}_{start_ms}_{end_ms}.json"
    if os.path.exists(key):
        return json.load(open(key))
    out, cursor = [], start_ms
    while cursor < end_ms:
        q = urllib.parse.urlencode({"symbol": symbol, "interval": interval,
                                    "startTime": cursor, "limit": 1000})
        for attempt in range(3):
            try:
                with urllib.request.urlopen(f"{BASE}?{q}", timeout=15) as r:
                    d = json.loads(r.read())
                break
            except Exception as e:
                if attempt == 2: raise
                time.sleep(2 * (attempt + 1))
        rows = d.get("data") or []
        if not rows: break
        rows = sorted(rows, key=lambda k: int(k["time"]))
        out += [{"t": int(k["time"]), "o": float(k["open"]), "h": float(k["high"]),
                 "l": float(k["low"]), "c": float(k["close"])} for k in rows
                if int(k["time"]) >= cursor]
        new_cursor = int(rows[-1]["time"]) + 60_000
        if new_cursor <= cursor: break
        cursor = new_cursor
        time.sleep(0.15)  # rate-limit courtesy
    out = [k for k in out if start_ms <= k["t"] <= end_ms]
    json.dump(out, open(key, "w"))
    return out

# ── outcome engine (pure — selftestable) ──────────────────────────────────
def simulate(candles, entry, tp, sl, direction, fee=FEE):
    """Walk candles; return dict(outcome, exit_px, bars, mfe_r, mae_r, r_net)."""
    long = direction == "LONG"
    risk = abs(entry - sl)
    if risk <= 0: return {"outcome": "BAD_LEVELS"}
    mfe = mae = 0.0
    for i, k in enumerate(candles):
        hi, lo = k["h"], k["l"]
        fav = (hi - entry) if long else (entry - lo)
        adv = (entry - lo) if long else (hi - entry)
        mfe, mae = max(mfe, fav / risk), max(mae, adv / risk)
        tp_hit = (hi >= tp) if long else (lo <= tp)
        sl_hit = (lo <= sl) if long else (hi >= sl)
        if tp_hit and sl_hit:  # same candle → conservative LOSS
            return _res("LOSS", sl, entry, risk, i, mfe, mae, long, fee)
        if sl_hit:
            return _res("LOSS", sl, entry, risk, i, mfe, mae, long, fee)
        if tp_hit:
            return _res("WIN", tp, entry, risk, i, mfe, mae, long, fee)
    last = candles[-1]["c"] if candles else entry
    return _res("EXPIRED", last, entry, risk, len(candles), mfe, mae, long, fee)

def _res(outcome, exit_px, entry, risk, bars, mfe, mae, long, fee):
    gross = (exit_px - entry) if long else (entry - exit_px)
    fee_r = (entry + exit_px) * fee / risk          # both sides, in R
    return {"outcome": outcome, "exit_px": exit_px, "bars": bars,
            "mfe_r": round(mfe, 3), "mae_r": round(mae, 3),
            "r_net": round(gross / risk - fee_r, 3)}

def lateness(mkt, entry, tp1, direction):
    denom = (tp1 - entry) if direction == "LONG" else (entry - tp1)
    move  = (mkt - entry) if direction == "LONG" else (entry - mkt)
    return round(move / denom, 3) if denom > 0 else None

# ── per-alert replay ──────────────────────────────────────────────────────
def replay(alert):
    ts = int(alert["ts_utc"]) * 1000
    end = ts + CAP_DAYS * 86_400_000
    pre  = fetch_klines(alert["symbol"], ts - 3_600_000, ts)          # 60m context
    post = fetch_klines(alert["symbol"], ts, end)
    if not post:
        return {"error": "NO_DATA"}
    d = alert["direction"]
    entry_a, sl = float(alert["entry"]), float(alert["sl"])
    tp1 = float(alert["tp1"])
    tp2 = float(alert["tp2"]) if alert.get("tp2") not in ("", None) else tp1
    mkt = post[0]["o"]
    mkt_slipped = mkt * (1 + SLIP) if d == "LONG" else mkt * (1 - SLIP)

    li = lateness(mkt, entry_a, tp1, d)
    mv60 = round((mkt - pre[0]["o"]) / pre[0]["o"] * 100, 3) if pre else None

    # S1: limit at alert entry — find fill within window
    s1 = {"outcome": "NEVER_FILLED"}
    fill_i = None
    win_end = min(len(post), FILL_WINDOW_H * 60)
    for i in range(win_end):
        k = post[i]
        if (k["l"] <= entry_a <= k["h"]):
            fill_i = i; break
        if (d == "LONG" and k["l"] <= entry_a) or (d == "SHORT" and k["h"] >= entry_a):
            fill_i = i; break
    if fill_i is not None:
        s1 = simulate(post[fill_i:], entry_a, tp1, sl, d)
    # S2: market entry, TP2 target
    sl_ok = (sl < mkt_slipped) if d == "LONG" else (sl > mkt_slipped)
    s2 = simulate(post, mkt_slipped, tp2, sl, d) if sl_ok else {"outcome": "SL_ALREADY_BREACHED"}
    adj_rr = round(abs(tp2 - mkt) / abs(mkt - sl), 3) if abs(mkt - sl) > 0 else None
    return {"mkt": mkt, "li": li, "move60m_pct": mv60, "adj_rr": adj_rr, "s1": s1, "s2": s2}

# ── aggregate report ──────────────────────────────────────────────────────
def bucket(rows, keyf, buckets):
    out = {}
    for lo, hi, name in buckets:
        sel = [r for r in rows if r.get(keyf) is not None and lo <= r[keyf] < hi]
        wins = [r for r in rows if r in sel and r["s2_outcome"] == "WIN"]
        out[name] = (len(sel), round(len(wins)/len(sel)*100,1) if sel else None,
                     round(sum(r["s2_r"] for r in sel), 2) if sel else None)
    return out

def write_report(rows, path="signal_report.md"):
    n = len(rows)
    def stats(prefix):
        done = [r for r in rows if r[f"{prefix}_outcome"] in ("WIN", "LOSS")]
        wins = [r for r in done if r[f"{prefix}_outcome"] == "WIN"]
        tot_r = sum(r[f"{prefix}_r"] for r in rows if isinstance(r[f"{prefix}_r"], float))
        return len(done), len(wins), (len(wins)/len(done)*100 if done else 0), tot_r
    d1, w1, wr1, r1 = stats("s1"); d2, w2, wr2, r2 = stats("s2")
    li_b = bucket(rows, "li", [(-9, .3, "LI<0.3"), (.3, .7, "0.3-0.7"), (.7, 1.0, "0.7-1.0"), (1.0, 99, ">1.0")])
    mv_b = bucket(rows, "move60m_pct", [(-99, 0, "neg 60m"), (0, 1, "0-1%"), (1, 3, "1-3%"), (3, 99, ">3%")])
    mfes = sorted(r["s2_mfe"] for r in rows if isinstance(r.get("s2_mfe"), float))
    med_mfe = mfes[len(mfes)//2] if mfes else None
    heartbreak = sum(1 for r in rows if r["s2_outcome"] == "LOSS" and isinstance(r.get("s2_mfe"), float)
                     and r.get("tp2_dist_r") and r["s2_mfe"] >= 0.75 * r["tp2_dist_r"])
    lines = [
        "# Signal Replay Report", f"_alerts analyzed: {n}_", "",
        f"## S1 as-alerted (entry→TP1): resolved {d1}, wins {w1}, WR {wr1:.1f}%, total {r1:+.2f}R",
        f"## S2 Utkarsh-style (market→TP2): resolved {d2}, wins {w2}, WR {wr2:.1f}%, total {r2:+.2f}R",
        f"never-filled S1: {sum(1 for r in rows if r['s1_outcome']=='NEVER_FILLED')}"
        f" · expired S2: {sum(1 for r in rows if r['s2_outcome']=='EXPIRED')}", "",
        "## Lateness buckets (n, S2 WR%, ΣR): " + json.dumps(li_b),
        "## 60m-momentum buckets: " + json.dumps(mv_b),
        f"## TP quality: median MFE {med_mfe}R · heartbreak (≥75% of way to TP2 then LOSS): {heartbreak}/{n}",
        f"## Shakeouts (SL hit but MFE later? see per-row mfe after loss): inspect replay_results.csv", "",
        "### Rule-change inputs (R1-R5): pick LI cutoff & adj_RR from buckets above; "
        "TP policy from MFE vs TP distances; SL from MAE distribution of winners.",
    ]
    open(path, "w").write("\n".join(lines))
    print("\n".join(lines))

# ── selftest (no network) ─────────────────────────────────────────────────
def selftest():
    C = lambda o,h,l,c: {"t":0,"o":o,"h":h,"l":l,"c":c}
    # LONG entry100 sl95 tp110 : TP path
    r = simulate([C(100,104,99,103), C(103,111,102,110)], 100, 110, 95, "LONG")
    assert r["outcome"]=="WIN" and abs(r["r_net"]-(2.0-(100+110)*FEE/5))<1e-6, r
    # SL path
    r = simulate([C(100,101,94,95)], 100, 110, 95, "LONG"); assert r["outcome"]=="LOSS", r
    # both in one candle → LOSS
    r = simulate([C(100,111,94,100)], 100, 110, 95, "LONG"); assert r["outcome"]=="LOSS", r
    # expired
    r = simulate([C(100,101,99,100)]*3, 100, 110, 95, "LONG"); assert r["outcome"]=="EXPIRED", r
    # SHORT win + MFE/MAE
    r = simulate([C(100,102,88,90)], 100, 90, 105, "SHORT")
    assert r["outcome"]=="WIN" and r["mae_r"]==0.4 and r["mfe_r"]>=2.0, r
    # lateness: mkt105 entry100 tp1 110 → 0.5 ; short mirror
    assert lateness(105,100,110,"LONG")==0.5 and lateness(95,100,90,"SHORT")==0.5
    print("SELFTEST OK — outcome engine, fees, MFE/MAE, lateness all correct")

def main():
    if "--selftest" in sys.argv: return selftest()
    if len(sys.argv) < 2: sys.exit("usage: replay_signals.py alerts.csv | --selftest")
    alerts = list(csv.DictReader(open(sys.argv[1])))
    print(f"replaying {len(alerts)} alerts…")
    out = []
    for i, a in enumerate(alerts):
        try:
            r = replay(a)
        except Exception as e:
            r = {"error": f"{type(e).__name__}: {e}"}
        row = {"iso": a["iso"], "symbol": a["symbol"], "direction": a["direction"],
               "conf": a["conf"], "entry": a["entry"], "sl": a["sl"], "tp1": a["tp1"], "tp2": a["tp2"],
               "mkt": r.get("mkt"), "li": r.get("li"), "move60m_pct": r.get("move60m_pct"),
               "adj_rr": r.get("adj_rr"),
               "s1_outcome": r.get("s1", {}).get("outcome", r.get("error", "ERR")),
               "s1_r": r.get("s1", {}).get("r_net", ""),
               "s2_outcome": r.get("s2", {}).get("outcome", r.get("error", "ERR")),
               "s2_r": r.get("s2", {}).get("r_net", ""),
               "s2_mfe": r.get("s2", {}).get("mfe_r", ""), "s2_mae": r.get("s2", {}).get("mae_r", ""),
               "s2_bars": r.get("s2", {}).get("bars", "")}
        try:
            e2 = float(row["mkt"]); slf = float(a["sl"]); tp2 = float(a["tp2"] or a["tp1"])
            row["tp2_dist_r"] = round(abs(tp2 - e2) / abs(e2 - slf), 3)
        except Exception:
            row["tp2_dist_r"] = ""
        out.append(row)
        print(f"[{i+1}/{len(alerts)}] {a['symbol']} {a['direction']}  S2={row['s2_outcome']} {row['s2_r']}R  LI={row['li']}")
    with open("replay_results.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
    # numeric coercion for report
    for r in out:
        for k in ("s1_r", "s2_r", "s2_mfe", "li", "move60m_pct", "tp2_dist_r"):
            try: r[k] = float(r[k])
            except Exception: r[k] = None
    write_report(out)
    print("\nwrote replay_results.csv + signal_report.md")

if __name__ == "__main__":
    main()
