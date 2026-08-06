"""Hidden Markov Model — hmm.py

Probabilistic state inference: maps observable market signals
(price returns, volume ratio, RSI) onto hidden states (BULL, BEAR, RANGING)
using pre-calibrated emission distributions.

No ML training required — emission parameters are hand-calibrated from
crypto market behaviour (conservative, not curve-fitted).

All computations use CLOSED candles only (no lookahead bias).

Functions:
  compute_observables(df)         → (ret, vol_ratio, rsi) on last closed candle
  emission_prob(state, obs)       → P(observables | hidden_state)
  infer_state(df)                 → (state, confidence_0_to_1, state_probs, reasons)
  hmm_analyze(src, symbol)        → full HMM dict (cached 30 min)
"""
from __future__ import annotations
import math, time
from markov import ALL_STATES, State, _mk_cache

# ─── Cache: share with markov.py TTL ─────────────────────────────────────────
_hmm_cache: dict = {}
HMM_TTL = 1800   # 30 minutes


# ─────────────────────────────────────────────────────────────────────────────
# EMISSION PARAMETERS
# Each state has a Gaussian(mean, std) for each observable:
#   ret      = 1-hour close-to-close return (percent)
#   vol_ratio= recent 5-bar volume / 20-bar avg volume
#   rsi      = RSI(14) value 0–100
#
# These are calibrated for crypto perp markets on 1h timeframe.
# Bull: positive returns, elevated volume, RSI 50–70
# Bear: negative returns, elevated volume, RSI 30–50
# Ranging: near-zero returns, low volume, RSI near 50
# ─────────────────────────────────────────────────────────────────────────────

EMISSION_PARAMS: dict[str, dict[str, tuple[float, float]]] = {
    #               (mean,  std)   — Gaussian parameters
    "BULL": {
        "ret":       ( 0.35,  0.60),   # +0.35% avg return per hour, std 0.60%
        "vol_ratio": ( 1.25,  0.45),   # Volume 25% above avg
        "rsi":       (62.0,   10.0),   # RSI typically 55–75
    },
    "BEAR": {
        "ret":       (-0.35,  0.60),   # negative returns
        "vol_ratio": ( 1.20,  0.45),   # elevated (panic selling)
        "rsi":       (38.0,   10.0),   # RSI 25–50
    },
    "RANGING": {
        "ret":       ( 0.00,  0.30),   # near-zero returns, tight range
        "vol_ratio": ( 0.80,  0.30),   # below-avg volume (no conviction)
        "rsi":       (50.0,    8.0),   # RSI near 50
    },
}

# Prior probabilities (uniform; adjust if you have regime priors)
STATE_PRIOR: dict[str, float] = {"BULL": 1/3, "BEAR": 1/3, "RANGING": 1/3}


# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _gaussian_pdf(x: float, mu: float, sigma: float) -> float:
    """Gaussian probability density (unnormalized is fine — we normalize later)."""
    if sigma <= 0:
        return 1.0
    z = (x - mu) / sigma
    return math.exp(-0.5 * z * z)   # omit 1/(sigma√2π) — cancels in normalization


def _ema_val(arr, span: int) -> float:
    """Compute final EMA value from array."""
    k = 2.0 / (span + 1)
    val = arr[0]
    for v in arr[1:]:
        val = val * (1 - k) + v * k
    return val


# ─────────────────────────────────────────────────────────────────────────────
# PUBLIC: compute_observables
# ─────────────────────────────────────────────────────────────────────────────

def compute_observables(df) -> tuple[float, float, float]:
    """Extract (ret_pct, vol_ratio, rsi14) from last CLOSED candle.

    Uses iloc[-2] as last confirmed closed candle (iloc[-1] = live/open candle).
    Returns (ret_pct, vol_ratio, rsi14).
    """
    closes = df["close"].values
    vols   = df["volume"].values if "volume" in df.columns else [1.0] * len(df)

    # Last CLOSED candle = index -2
    if len(closes) < 16:
        return 0.0, 1.0, 50.0

    idx = len(closes) - 2   # last confirmed

    # ── 1h return on last closed candle ──────────────────────────────────────
    prev_close = float(closes[idx - 1])
    curr_close = float(closes[idx])
    ret_pct = ((curr_close - prev_close) / prev_close * 100.0) if prev_close > 0 else 0.0

    # ── Volume ratio ─────────────────────────────────────────────────────────
    vol_window = vols[max(0, idx-19):idx+1]   # up to 20 bars
    if len(vol_window) >= 5:
        vol_avg    = sum(vol_window) / len(vol_window)
        vol_recent = sum(vol_window[-5:]) / 5
        vol_ratio  = vol_recent / vol_avg if vol_avg > 0 else 1.0
    else:
        vol_ratio = 1.0

    # ── RSI(14) on closed candles ─────────────────────────────────────────────
    c = [float(v) for v in closes[:idx+1]]
    rsi_len = 14
    if len(c) >= rsi_len + 1:
        deltas = [c[i] - c[i-1] for i in range(1, len(c))]
        gains  = [max(d, 0) for d in deltas[-rsi_len:]]
        losses = [max(-d, 0) for d in deltas[-rsi_len:]]
        ag = sum(gains)  / rsi_len
        al = sum(losses) / rsi_len
        if al == 0:
            rsi = 100.0
        elif ag == 0:
            rsi = 0.0
        else:
            rsi = 100.0 - 100.0 / (1.0 + ag / al)
    else:
        rsi = 50.0

    return round(ret_pct, 4), round(vol_ratio, 4), round(rsi, 2)


# ─────────────────────────────────────────────────────────────────────────────
# PUBLIC: emission_prob
# ─────────────────────────────────────────────────────────────────────────────

def emission_prob(state: str, obs: tuple[float, float, float]) -> float:
    """P(observables | state) — product of independent Gaussian PDFs.

    obs = (ret_pct, vol_ratio, rsi14)
    Returns unnormalized likelihood (positive float; higher = more likely).
    """
    params = EMISSION_PARAMS.get(state)
    if not params:
        return 1.0

    ret_pct, vol_ratio, rsi = obs

    p_ret = _gaussian_pdf(ret_pct,   *params["ret"])
    p_vol = _gaussian_pdf(vol_ratio, *params["vol_ratio"])
    p_rsi = _gaussian_pdf(rsi,       *params["rsi"])

    # Product of independent likelihoods
    return p_ret * p_vol * p_rsi


# ─────────────────────────────────────────────────────────────────────────────
# PUBLIC: infer_state — Bayesian update: posterior ∝ prior × likelihood
# ─────────────────────────────────────────────────────────────────────────────

def infer_state(df) -> tuple[State, float, dict[str, float], list[str]]:
    """Infer hidden market state from observables via Bayes' theorem.

    P(state | obs) ∝ P(obs | state) × P(state)

    Returns:
      (state, confidence_0_to_1, state_probabilities_dict, reasons)
    """
    obs = compute_observables(df)
    ret_pct, vol_ratio, rsi = obs

    reasons = [
        f"1h return: {ret_pct:+.2f}%",
        f"Volume ratio: {vol_ratio:.2f}× 20-bar avg",
        f"RSI(14): {rsi:.1f}",
    ]

    # Compute posterior for each state
    posteriors: dict[str, float] = {}
    for state in ALL_STATES:
        likelihood = emission_prob(state, obs)
        prior      = STATE_PRIOR.get(state, 1/3)
        posteriors[state] = likelihood * prior

    # Normalize
    total = sum(posteriors.values())
    if total <= 0:
        probs = {s: 1/3 for s in ALL_STATES}
    else:
        probs = {s: round(posteriors[s] / total, 4) for s in ALL_STATES}

    # Best state
    best_state = max(probs, key=probs.get)
    confidence = probs[best_state]

    # Human-readable interpretation
    conf_label = "high" if confidence >= 0.65 else "moderate" if confidence >= 0.45 else "low"
    reasons.append(
        f"HMM infers {best_state} with {confidence:.0%} confidence ({conf_label})"
    )

    # Add runner-up if close
    sorted_states = sorted(probs, key=probs.get, reverse=True)
    runner_up = sorted_states[1]
    if probs[runner_up] >= 0.25:
        reasons.append(f"Alternative: {runner_up} ({probs[runner_up]:.0%}) — mixed signal")

    return best_state, round(confidence, 3), probs, reasons


# ─────────────────────────────────────────────────────────────────────────────
# PUBLIC: hmm_analyze — entry point, cached per symbol
# ─────────────────────────────────────────────────────────────────────────────

def hmm_analyze(src, symbol: str) -> dict:
    """Full HMM analysis for one symbol — fetches 1h klines, runs infer_state.

    Cached for HMM_TTL seconds per symbol.
    Returns:
      {
        symbol, state, confidence,
        state_probs: {BULL: float, BEAR: float, RANGING: float},
        observables: {ret_pct, vol_ratio, rsi},
        reasons, lookahead_safe, ts
      }
    """
    cached = _hmm_cache.get(symbol)
    if cached and time.time() - cached["ts"] < HMM_TTL:
        return cached["result"]

    try:
        df = src.klines(symbol, "1h")
        state, conf, probs, reasons = infer_state(df)
        obs = compute_observables(df)

        result = {
            "symbol":      symbol,
            "state":       state,
            "confidence":  conf,
            "state_probs": probs,
            "observables": {
                "ret_pct":   obs[0],
                "vol_ratio": obs[1],
                "rsi":       obs[2],
            },
            "reasons":        reasons,
            "lookahead_safe": True,
            "ts":             time.time(),
        }

        _hmm_cache[symbol] = {"result": result, "ts": time.time()}
        return result

    except Exception as e:
        err = {
            "symbol":      symbol,
            "state":       "RANGING",
            "confidence":  0.33,
            "state_probs": {s: 1/3 for s in ALL_STATES},
            "observables": {"ret_pct": 0.0, "vol_ratio": 1.0, "rsi": 50.0},
            "reasons":     [f"Error: {str(e)[:80]}"],
            "lookahead_safe": True,
            "error":       str(e)[:80],
            "ts":          time.time(),
        }
        _hmm_cache[symbol] = {"result": err, "ts": time.time()}
        return err
