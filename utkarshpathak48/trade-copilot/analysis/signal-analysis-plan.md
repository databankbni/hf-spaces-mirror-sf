# Workstream 1 — Signal Performance Analysis Plan
_2026-07-11 · execution-ready · provider-agnostic. Goal: measure whether the ≥8.8 alerts make money under Utkarsh's REAL trading style, quantify lateness and TP quality, and produce rule changes for the automation._

## 1. THE THREE QUESTIONS THIS MUST ANSWER
Q1. Of the last ~50 alerts, how many would have been profitable if we entered AT MARKET the moment the alert arrived (a) targeting TP1 as given, (b) targeting TP2 as given (Utkarsh's real style)?
Q2. How often was the move "already captured" at alert time (price already run toward/past TP1)? → the LATENESS problem.
Q3. Are TPs/SLs placed correctly? (TP set where price never reaches → market reverses; SL too tight → shaken out before the move) → measured via MFE/MAE, not opinion.

## 2. DATA ACQUISITION (blocker — needs Utkarsh, ~3 minutes)
The Space keeps NO alert history (/tmp resets on every restart/deploy). The only complete record is the Telegram chat.
- Utkarsh: Telegram DESKTOP app → open the bot chat → ⋮ → Export chat history → Format: **JSON** (machine-readable; HTML also parseable as fallback) → include messages only, no media → gives `result.json`.
- Upload the file to the working session.
Alert message shape to parse (from telegram_alert.py build_message): first line `{emoji} {SYM} {DIRECTION} · {conf}/10`; lines with `Entry`, `SL`, `TP1 … R/R`, `TP2`, `TP3`; timestamp = Telegram message `date` (ISO, convert to UTC epoch). Ignore heartbeats ("Trade Copilot alive"), test messages, skip-notices.
Parser spec: `parse_alerts.py` → CSV/JSON rows: {ts_utc, symbol, direction, conf, entry, sl, tp1, tp2, tp3}. Dedup: same symbol+direction within 4h keep first (mirrors alert dedup). Take the most recent 50 (or all, if fewer).

## 3. MARKET DATA FOR REPLAY
- Source: BingX public klines `/openApi/swap/v3/quote/klines` — **1m interval** from alert_ts forward until outcome or +7 days cap; plus 15m for context. Pagination: 500/call with startTime (pattern already exists in backtest.py `_fetch_klines_paginated`).
- ⚠ VERIFY at build time: how far back BingX serves 1m candles (if <30 days, older alerts fall back to 5m replay; note precision loss per alert). Binance fallback klines OK from a local machine (geo-block applies to HF hosts, not Utkarsh's Mac — analysis can run locally).
- Entry price for "market entry" simulation = open of the first 1m candle AFTER alert_ts (+1 candle to model reaction delay; also compute a +60s slippage variant). Apply taker fee 0.05% side + 0.05% close + 0.05% adverse slippage.

## 4. REPLAY ENGINE (`replay_signals.py`) — per alert, compute BOTH scenarios
S1 "as-alerted": entry=alert entry price (only if price returns to it within 12h — else mark NEVER_FILLED), TP=TP1, SL=SL.
S2 "Utkarsh-style": entry=market at alert time, TP=TP2 (unchanged from alert), SL=SL (unchanged).
Outcome rules (conservative, mirrors signal_log): walk 1m candles; TP touched first → WIN; SL touched first → LOSS; both in same candle → LOSS; neither in 7 days → EXPIRED (record final R). Record: outcome, bars_to_outcome, hours_to_outcome.
Per-alert derived metrics:
- **Lateness Index LI** = (market_price_at_alert − alert_entry) / (tp1 − alert_entry), direction-signed. LI≥1 = TP1 already gone at alert time. Also record `move_60m_before` = % change in the 60m before alert (momentum context).
- **MFE / MAE** (from S2 market entry, in R units where 1R = |entry−SL|): max favorable excursion and max adverse excursion before outcome. These are the TP/SL truth-tellers:
  * If median MFE ≥ TP2 distance but win rate low → TPs fine, exits fine — look elsewhere.
  * If median MFE lands between TP1 and TP2 → TP2 is structurally too far for late entries → rule change: dynamic TP (e.g., TP = min(TP2, entry + 0.8×median-MFE-multiple)).
  * If MAE frequently ~0.8–1.0R on eventual winners → SL too tight → widen SL or reduce leverage.
- **adj_RR at alert** = |tp2−market| / |market−sl| (what the automation's drift gate would have seen).

## 5. AGGREGATE REPORT (`signal_report.md` + CSV)
- Headline: S1 vs S2 win rates, avg R, total R, net $ on $10 all-in at 4× and 6× (fees+funding included), max drawdown sequence, expectancy/trade.
- Lateness: LI distribution (median, % of alerts with LI>0.5, >0.7, >1.0); win rate bucketed by LI (LI<0.3 vs 0.3-0.7 vs >0.7) → directly tests "we arrive after the move".
- Momentum: win rate bucketed by move_60m_before (did spike-chasing alerts lose?).
- TP quality: MFE distribution vs TP1/TP2 distances; % trades where price came within 0.25R of TP2 then reversed to SL ("heartbreak rate").
- SL quality: MAE distribution on winners; shakeout rate (SL hit, then price reaches TP2 within original window).
- By confidence band (8.8-9.0 vs 9.0+), by direction, by HMM state if recoverable, by symbol.
- Honest caveats section: n≈50 → binomial 95% CI is ±~14pp on win rate; no regime diversity; survivorship of a single month. NO strategy change ships on this sample alone without the paper-trading confirmation phase.

## 6. DECISION RULES THE REPORT MUST OUTPUT (feeds automation-architecture-v2)
R1. Momentum/lateness gate calibration: the LI threshold (default 0.70) and adj_RR minimum (default 1.2) get replaced by the empirically best cutoffs from §5 buckets.
R2. TP policy: keep TP2-as-given vs dynamic-MFE-based TP vs TP1.5 (midpoint) — pick by expectancy comparison.
R3. SL policy: keep vs widen (e.g., 1.5×ATR) with leverage reduced to keep $-risk equal.
R4. Threshold: does 9.0+ outperform 8.8+ enough to justify fewer trades?
R5. Skip-list: symbols/regimes with systematically bad replay results.

## 7. GOING FORWARD (so this analysis never needs Telegram export again)
Add `alert_ledger.py` to the Space at next deploy: every alert (and every skip) appended to a persistent ledger (Cloudflare KV via existing relay, or HF Dataset) with full card snapshot at alert time. The paper trader (Workstream 2) reads/writes the same ledger. This is a REQUIRED precursor to automation regardless of analysis outcome.

## 8. EXECUTION CHECKLIST
[ ] Utkarsh exports Telegram chat JSON → upload
[ ] Build parse_alerts.py → alerts.csv (~50 rows)
[ ] Build replay_signals.py (klines fetch + S1/S2 + metrics) — run LOCALLY (Binance fallback allowed locally)
[ ] Generate signal_report.md + buckets + decision rules R1-R5
[ ] Review with Utkarsh → lock rule changes into automation config
[ ] Ship alert_ledger.py with next deploy
