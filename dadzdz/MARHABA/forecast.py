# Marhaba forecasting service — version 3 (typed Chronos-2 dataframe fix)
from __future__ import annotations

import os
import sqlite3
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from threading import RLock


class ForecastService:
    """Persist flow aggregates and expose a zero-shot forecasting boundary.

    Chronos-2 is loaded lazily on the first forecast request. Until enough local
    history is available, the API returns a transparent seasonal baseline rather
    than fabricating a model prediction.
    """

    def __init__(self, db_path: str | None = None) -> None:
        self.db_path = db_path or os.getenv("FORECAST_DB_PATH", "data/forecast.db")
        os.makedirs(os.path.dirname(self.db_path) or ".", exist_ok=True)
        self._lock = RLock()
        self._pipeline = None
        self._model_error: str | None = None
        with self._connect() as conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS vehicle_flow (
                    timestamp TEXT NOT NULL,
                    zone TEXT NOT NULL,
                    direction TEXT NOT NULL,
                    vehicle_type TEXT NOT NULL,
                    count INTEGER NOT NULL DEFAULT 1
                )"""
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_vehicle_flow_zone_time ON vehicle_flow(zone, timestamp)")

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def record_crossing(self, zone: str, direction: str, vehicle_type: str, timestamp: str | None = None) -> None:
        observed = timestamp or datetime.now(UTC).isoformat()
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO vehicle_flow(timestamp, zone, direction, vehicle_type, count) VALUES (?, ?, ?, ?, 1)",
                (observed, zone, direction, vehicle_type),
            )

    def status(self) -> dict:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS n, MAX(timestamp) AS latest FROM vehicle_flow").fetchone()
        installed = self._pipeline is not None
        return {
            "model": "amazon/chronos-2",
            "mode": "zero_shot" if installed else "lazy",
            "backend": "chronos-2" if installed else "seasonal_baseline",
            "available": self._model_error is None,
            "model_error": self._model_error,
            "data_points": int(row["n"] or 0),
            "last_observation": row["latest"],
            "minimum_points": 12,
        }

    def _history(self, zone: str, direction: str, limit: int = 4096, bucket_minutes: int = 60) -> list[tuple[datetime, float]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT timestamp, count FROM vehicle_flow WHERE zone = ? AND direction = ? ORDER BY timestamp DESC LIMIT ?",
                (zone, direction, limit * 20),
            ).fetchall()
        buckets: dict[datetime, float] = defaultdict(float)
        for row in reversed(rows):
            try:
                ts = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00")).astimezone(UTC)
            except ValueError:
                continue
            minute = (ts.minute // bucket_minutes) * bucket_minutes
            bucket = ts.replace(minute=minute, second=0, microsecond=0)
            buckets[bucket] += float(row["count"])
        return sorted(buckets.items())[-limit:]

    def _load_chronos(self):
        if self._pipeline is not None or self._model_error is not None:
            return self._pipeline
        try:
            import torch
            from chronos import Chronos2Pipeline

            device = "cuda" if torch.cuda.is_available() else "cpu"
            self._pipeline = Chronos2Pipeline.from_pretrained("amazon/chronos-2", device_map=device)
        except Exception as exc:  # pragma: no cover - depends on optional GPU package
            self._model_error = str(exc)
        return self._pipeline

    def _baseline(self, history: list[tuple[datetime, float]], horizon: int, bucket_minutes: int) -> list[dict]:
        values = [value for _, value in history]
        average = sum(values[-24:]) / max(1, len(values[-24:]))
        last = history[-1][0] if history else datetime.now(UTC)
        return [
            {"timestamp": (last + timedelta(minutes=bucket_minutes * step)).isoformat(), "p10": round(average * 0.65, 2), "p50": round(average, 2), "p90": round(average * 1.35, 2)}
            for step in range(1, horizon + 1)
        ]

    def forecast(self, zone: str, horizon: int = 24, bucket_minutes: int = 60) -> dict:
        horizon = max(1, min(horizon, 1024))
        history_in = self._history(zone, "in", bucket_minutes=bucket_minutes)
        history_out = self._history(zone, "out", bucket_minutes=bucket_minutes)
        history = history_in if len(history_in) >= len(history_out) else history_out
        if len(history) < 12:
            return {
                "zone": zone,
                "model": "seasonal_baseline",
                "status": "insufficient_history",
                "history_points": len(history),
                "forecast": self._baseline(history, horizon, bucket_minutes),
            }

        pipeline = self._load_chronos()
        if pipeline is None:
            return {
                "zone": zone,
                "model": "seasonal_baseline",
                "status": "model_unavailable",
                "model_error": self._model_error,
                "history_points": len(history),
                "forecast": self._baseline(history, horizon, bucket_minutes),
            }

        try:  # Chronos-2's pandas API keeps this adapter compatible with upstream releases.
            import pandas as pd

            # Chronos-2 expects a typed tabular frame. Passing timezone-aware
            # Python objects leaves an object/reference array and triggers
            # "Cannot change data-type for array of references" in inference.
            timestamps = pd.DatetimeIndex(
                pd.to_datetime([ts for ts, _ in history], utc=True)
            ).tz_localize(None)
            # Keep the three columns in the dtypes used by Chronos' public
            # predict_df example.  In particular, avoid pandas extension
            # StringDtype: older chronos releases convert it through a NumPy
            # object/reference array and raise a dtype conversion error.
            frame = pd.DataFrame(
                {
                    "id": [str(zone)] * len(history),
                    "timestamp": timestamps,
                    "target": [float(value) for _, value in history],
                },
                columns=["id", "timestamp", "target"],
            )
            frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=False)
            frame["target"] = pd.to_numeric(frame["target"], errors="raise").astype("float64")
            predicted = pipeline.predict_df(frame, prediction_length=horizon, quantile_levels=[0.1, 0.5, 0.9], id_column="id", timestamp_column="timestamp", target="target")
            numeric = predicted.select_dtypes(include="number")
            columns = list(numeric.columns)
            median = next((name for name in columns if "0.5" in str(name) or "50" in str(name)), columns[-1] if columns else None)
            low = next((name for name in columns if "0.1" in str(name) or "10" in str(name)), median)
            high = next((name for name in columns if "0.9" in str(name) or "90" in str(name)), median)
            last = history[-1][0]
            forecast = [{"timestamp": (last + timedelta(minutes=bucket_minutes * (i + 1))).isoformat(), "p10": round(float(predicted.iloc[i][low]), 2), "p50": round(float(predicted.iloc[i][median]), 2), "p90": round(float(predicted.iloc[i][high]), 2)} for i in range(min(horizon, len(predicted)))]
            return {"zone": zone, "model": "amazon/chronos-2", "status": "ok", "history_points": len(history), "forecast": forecast}
        except Exception as exc:  # Keep the API available if an upstream format changes.
            return {"zone": zone, "model": "seasonal_baseline", "status": "inference_error", "model_error": str(exc), "history_points": len(history), "forecast": self._baseline(history, horizon, bucket_minutes)}