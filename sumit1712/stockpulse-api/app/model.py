"""Prediction engine.

- Direction: XGBoost classifier → P(next close > today's close)
- Price targets: XGBoost regressors on cumulative h-day returns, h = 1..7
- Honesty: walk-forward (expanding window) backtest → out-of-sample accuracy,
  reported alongside every prediction. No lookahead leakage: features at day t
  only use data up to t; labels are strictly future.
"""
import numpy as np
import pandas as pd
from sklearn.model_selection import TimeSeriesSplit
from xgboost import XGBClassifier, XGBRegressor

from .indicators import add_indicators, FEATURE_COLS

HORIZONS = list(range(1, 8))  # 1..7 days


def _clf() -> XGBClassifier:
    return XGBClassifier(
        n_estimators=250, max_depth=3, learning_rate=0.05,
        subsample=0.8, colsample_bytree=0.8, reg_lambda=2.0,
        eval_metric="logloss", n_jobs=2, verbosity=0,
    )


def _reg() -> XGBRegressor:
    return XGBRegressor(
        n_estimators=250, max_depth=3, learning_rate=0.05,
        subsample=0.8, colsample_bytree=0.8, reg_lambda=2.0,
        n_jobs=2, verbosity=0,
    )


def build_dataset(df: pd.DataFrame) -> pd.DataFrame:
    data = add_indicators(df)
    data["y_dir"] = (data["Close"].shift(-1) > data["Close"]).astype(int)
    for h in HORIZONS:
        data[f"y_ret_{h}"] = data["Close"].shift(-h) / data["Close"] - 1
    return data


def backtest_direction(data: pd.DataFrame, n_splits: int = 5) -> dict:
    """Expanding-window walk-forward accuracy on out-of-sample folds."""
    valid = data.dropna(subset=FEATURE_COLS + ["y_dir"]).iloc[:-1]
    X, y = valid[FEATURE_COLS].values, valid["y_dir"].values
    if len(valid) < 300:
        return {"accuracy": None, "n_test": 0, "baseline": None}

    tscv = TimeSeriesSplit(n_splits=n_splits, test_size=max(30, len(valid) // 12))
    correct = total = 0
    for train_idx, test_idx in tscv.split(X):
        model = _clf()
        model.fit(X[train_idx], y[train_idx])
        preds = model.predict(X[test_idx])
        correct += int((preds == y[test_idx]).sum())
        total += len(test_idx)

    baseline = float(max(y.mean(), 1 - y.mean()))  # always-majority guess
    return {
        "accuracy": round(correct / total, 4) if total else None,
        "n_test": total,
        "baseline": round(baseline, 4),
    }


def predict(df: pd.DataFrame) -> dict:
    data = build_dataset(df)
    feat_ready = data.dropna(subset=FEATURE_COLS)
    latest_X = feat_ready[FEATURE_COLS].iloc[[-1]].values
    last_close = float(df["Close"].iloc[-1])

    # --- direction ---
    dir_rows = data.dropna(subset=FEATURE_COLS + ["y_dir"]).iloc[:-1]
    clf = _clf()
    clf.fit(dir_rows[FEATURE_COLS].values, dir_rows["y_dir"].values)
    p_up = float(clf.predict_proba(latest_X)[0, 1])

    # --- price targets 1..7 days ---
    targets = []
    for h in HORIZONS:
        rows = data.dropna(subset=FEATURE_COLS + [f"y_ret_{h}"])
        reg = _reg()
        reg.fit(rows[FEATURE_COLS].values, rows[f"y_ret_{h}"].values)
        pred_ret = float(reg.predict(latest_X)[0])
        resid_std = float(
            np.std(rows[f"y_ret_{h}"].values - reg.predict(rows[FEATURE_COLS].values))
        )
        targets.append({
            "horizon_days": h,
            "expected_return_pct": round(pred_ret * 100, 2),
            "price_target": round(last_close * (1 + pred_ret), 2),
            "range_low": round(last_close * (1 + pred_ret - resid_std), 2),
            "range_high": round(last_close * (1 + pred_ret + resid_std), 2),
        })

    backtest = backtest_direction(data)

    return {
        "last_close": round(last_close, 2),
        "direction": {
            "prob_up": round(p_up, 4),
            "call": "UP" if p_up >= 0.5 else "DOWN",
            "confidence": round(abs(p_up - 0.5) * 2, 4),
        },
        "targets": targets,
        "backtest": backtest,
    }
