from __future__ import annotations

import csv
import json
import logging
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

import numpy as np
import pandas as pd

from tsfm_bench.data.interface import DatasetMetadata, TimeSeriesRecord

logger = logging.getLogger(__name__)

DEFAULT_SOURCE_DOMAINS: dict[str, str] = {
    "open_meteo_weather": "Weather",
    "open_meteo_air_quality": "Air Quality",
    "nasa_power": "Weather",
    "usgs_water": "Hydrology",
    "noaa_coops": "Ocean",
    "noaa_ndbc": "Ocean",
    "gbfs_citibike": "Transport",
    "binance": "Finance",
    "coingecko": "Finance",
    "wikimedia_pageviews": "Web",
    "nws_observations": "Weather",
    "usgs_earthquake": "Hazards",
    "noaa_ncei": "Weather",
}

FREQ_ALIASES = {
    "1h": "1h",
    "6min": "6min",
    "10min": "10min",
    "15min": "15min",
    "1d": "1D",
    "snapshot": "1h",
}


@dataclass(frozen=True)
class _TsBenchSettings:
    ts_bench_root: Path
    output_subdir: str = "data/sample_week"
    collect_days: int = 7
    collect_timeout: int = 45
    limit_entities: int = 10
    task_limit: int = 20
    max_tasks_per_dataset: int = 1
    min_future_steps: int = 1
    skip_frequencies: tuple[str, ...] = ("snapshot",)
    auto_refresh: bool = True


@dataclass(frozen=True)
class _TaskSpec:
    task_id: str
    dataset_id: str
    source_id: str
    domain: str
    target_variable_id: str
    frequency: str
    gluonts_freq: str
    prediction_length: int
    task_dir: Path
    leaderboard_name: str


class TsBenchDataSource:
    """Live TS-Bench data: refresh via collect_weekly_data.py, read exported tasks."""

    def __init__(
        self,
        settings: _TsBenchSettings,
        source_domains: dict[str, str],
        tasks: tuple[_TaskSpec, ...],
        fetched_at: str = "",
    ):
        self._settings = settings
        self._source_domains = source_domains
        self._tasks = {task.task_id: task for task in tasks}
        self._fetched_at = fetched_at

    @classmethod
    def from_config(cls, payload: dict[str, Any]) -> TsBenchDataSource:
        raw = payload.get("settings", {})
        root_value = os.environ.get("TS_BENCH_ROOT") or raw.get("ts_bench_root", "../TS-Bench")
        ts_bench_root = Path(root_value).expanduser().resolve()
        settings = _TsBenchSettings(
            ts_bench_root=ts_bench_root,
            output_subdir=str(raw.get("output_subdir", "data/sample_week")),
            collect_days=int(raw.get("collect_days", 7)),
            collect_timeout=int(raw.get("collect_timeout", 45)),
            limit_entities=int(raw.get("limit_entities", 10)),
            task_limit=int(raw.get("task_limit", 20)),
            max_tasks_per_dataset=int(raw.get("max_tasks_per_dataset", 1)),
            min_future_steps=int(raw.get("min_future_steps", 1)),
            skip_frequencies=tuple(raw.get("skip_frequencies", ["snapshot"])),
            auto_refresh=bool(raw.get("auto_refresh", True)),
        )
        source_domains = {**DEFAULT_SOURCE_DOMAINS, **payload.get("source_domains", {})}
        source = cls(settings=settings, source_domains=source_domains, tasks=())
        source._load_tasks()
        return source

    @property
    def data_root(self) -> Path:
        return self._settings.ts_bench_root / self._settings.output_subdir

    def refresh(self) -> None:
        root = self._settings.ts_bench_root
        output_dir = self.data_root
        collect_script = root / "collect_weekly_data.py"
        export_script = root / "export_model_inputs.py"
        if not collect_script.exists():
            raise FileNotFoundError(f"TS-Bench collect script not found: {collect_script}")

        logger.info("Collecting TS-Bench data → %s", output_dir)
        collect_cmd = [
            sys.executable,
            str(collect_script),
            "--days",
            str(self._settings.collect_days),
            "--output",
            self._settings.output_subdir,
            "--timeout",
            str(self._settings.collect_timeout),
            "--limit-entities",
            str(self._settings.limit_entities),
            "--max-tasks-per-dataset",
            str(self._settings.max_tasks_per_dataset),
        ]
        subprocess.run(collect_cmd, cwd=root, check=True)

        normalized = self._settings.output_subdir + "/normalized"
        model_inputs = self._settings.output_subdir + "/model_inputs_latest"
        if export_script.exists():
            logger.info("Exporting TS-Bench model inputs → %s", self.data_root / "model_inputs_latest")
            export_cmd = [
                sys.executable,
                str(export_script),
                "--input",
                normalized,
                "--output",
                model_inputs,
                "--limit",
                str(self._settings.task_limit),
            ]
            subprocess.run(export_cmd, cwd=root, check=True)

        self._load_tasks()

    def _load_tasks(self) -> None:
        summary_path = self.data_root / "summary.json"
        if summary_path.exists():
            summary = json.loads(summary_path.read_text())
            self._fetched_at = summary.get("generated_at", "")
        else:
            self._fetched_at = datetime.now(timezone.utc).isoformat()

        source_by_dataset = self._load_dataset_sources()
        tasks = self._load_task_specs(source_by_dataset)
        self._tasks = {task.task_id: task for task in tasks}
        logger.info("Loaded %d TS-Bench tasks from %s", len(tasks), self.data_root)

    def _load_dataset_sources(self) -> dict[str, str]:
        entities_path = self.data_root / "normalized" / "entities.csv"
        mapping: dict[str, str] = {}
        if not entities_path.exists():
            return mapping
        with entities_path.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                mapping.setdefault(row["dataset_id"], row["source_id"])
        return mapping

    def _load_task_specs(self, source_by_dataset: dict[str, str]) -> tuple[_TaskSpec, ...]:
        manifest_path = self.data_root / "model_inputs_latest" / "manifest.json"
        if not manifest_path.exists():
            manifest_path = self.data_root / "model_inputs_latest" / "manifest.csv"
        if not manifest_path.exists():
            raise FileNotFoundError(
                f"No TS-Bench manifest under {self.data_root / 'model_inputs_latest'}. "
                "Run collect_weekly_data.py and export_model_inputs.py first."
            )

        entries: list[dict[str, Any]]
        if manifest_path.suffix == ".json":
            entries = json.loads(manifest_path.read_text())
        else:
            with manifest_path.open(newline="", encoding="utf-8") as handle:
                entries = list(csv.DictReader(handle))

        specs: list[_TaskSpec] = []
        for entry in entries:
            future_rows = int(entry.get("future_target_rows", 0))
            if future_rows < self._settings.min_future_steps:
                continue

            task_id = entry["task_id"]
            task_dir = self.data_root / "model_inputs_latest" / task_id
            task_json = task_dir / "task.json"
            if not task_json.exists():
                continue

            task = json.loads(task_json.read_text())
            raw_freq = str(task.get("frequency", "1h"))
            if raw_freq in self._settings.skip_frequencies:
                continue

            dataset_id = task["dataset_id"]
            source_id = source_by_dataset.get(dataset_id, dataset_id.split("_")[0])
            domain = self._source_domains.get(source_id, "Other")
            gluonts_freq = FREQ_ALIASES.get(raw_freq, raw_freq)
            pred_len = int(task.get("horizon_length", future_rows))
            variable = task["target_variable_id"]
            leaderboard_name = f"{dataset_id}_{variable}"

            specs.append(
                _TaskSpec(
                    task_id=task_id,
                    dataset_id=dataset_id,
                    source_id=source_id,
                    domain=domain,
                    target_variable_id=variable,
                    frequency=raw_freq,
                    gluonts_freq=gluonts_freq,
                    prediction_length=pred_len,
                    task_dir=task_dir,
                    leaderboard_name=leaderboard_name,
                )
            )
        return tuple(specs)

    def list_datasets(self) -> list[str]:
        return sorted(self._tasks.keys())

    def get_metadata(self, name: str) -> DatasetMetadata:
        task = self._require_task(name)
        return DatasetMetadata(
            name=name,
            domain=task.domain,
            frequency=task.gluonts_freq,
            num_variates=1,
            terms=("short",),
            source_type="ts_bench",
        )

    def get_prediction_length(self, name: str) -> int:
        return self._require_task(name).prediction_length

    def stream(self, name: str) -> Iterator[TimeSeriesRecord]:
        task = self._require_task(name)
        context_path = task.task_dir / "context.csv"
        future_path = task.task_dir / "future_target.csv"
        if not context_path.exists() or not future_path.exists():
            raise FileNotFoundError(f"Missing task CSVs for {name}")

        context = pd.read_csv(context_path)
        future = pd.read_csv(future_path)
        target_col = task.target_variable_id
        if target_col not in context.columns:
            raise RuntimeError(f"Target column {target_col} missing in {context_path}")

        context_vals = pd.to_numeric(context[target_col], errors="coerce").to_numpy(dtype=np.float32)
        future_vals = pd.to_numeric(future[target_col], errors="coerce").to_numpy(dtype=np.float32)
        values = np.concatenate([context_vals, future_vals])
        mask = ~np.isnan(values)
        values = values[mask]
        if len(values) < task.prediction_length + 2:
            raise RuntimeError(
                f"Insufficient data for {name}: {len(values)} points, "
                f"need > {task.prediction_length + 2}"
            )

        timestamps = list(context["timestamp"]) + list(future["timestamp"])
        timestamps = [timestamps[i] for i, keep in enumerate(mask) if keep]
        start_ts = pd.Timestamp(timestamps[0])
        freq = pd.tseries.frequencies.to_offset(task.gluonts_freq)

        yield TimeSeriesRecord(
            item_id=task.leaderboard_name.replace("/", "_"),
            target=values,
            start=str(pd.Period(start_ts, freq=freq)),
            freq=task.gluonts_freq,
        )

    def leaderboard_dataset_name(self, name: str) -> str:
        task = self._require_task(name)
        return f"{task.leaderboard_name}/{task.gluonts_freq}/short"

    def fetched_at(self) -> str:
        return self._fetched_at or datetime.now(timezone.utc).isoformat()

    def _require_task(self, name: str) -> _TaskSpec:
        if name not in self._tasks:
            raise KeyError(f"Unknown TS-Bench task: {name}")
        return self._tasks[name]
