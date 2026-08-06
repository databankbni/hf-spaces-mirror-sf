from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Iterator

import numpy as np
import pandas as pd

from tsfm_bench.data.interface import DatasetMetadata, TimeSeriesRecord


@dataclass
class _SyntheticSpec:
    name: str
    domain: str
    frequency: str
    num_variates: int
    terms: tuple[str, ...]
    n_series: int
    series_length: int
    seed: int


DEFAULT_SYNTHETIC_SPECS: tuple[_SyntheticSpec, ...] = (
    _SyntheticSpec(
        name="synthetic_energy/H",
        domain="Energy",
        frequency="H",
        num_variates=4,
        terms=("short", "medium", "long"),
        n_series=40,
        series_length=5000,
        seed=11,
    ),
    _SyntheticSpec(
        name="synthetic_finance/D",
        domain="Econ/Fin",
        frequency="D",
        num_variates=2,
        terms=("short",),
        n_series=35,
        series_length=1200,
        seed=22,
    ),
    _SyntheticSpec(
        name="synthetic_healthcare/D",
        domain="Healthcare",
        frequency="D",
        num_variates=1,
        terms=("short", "medium"),
        n_series=30,
        series_length=2000,
        seed=33,
    ),
    _SyntheticSpec(
        name="synthetic_retail/W",
        domain="Sales",
        frequency="W",
        num_variates=3,
        terms=("short",),
        n_series=25,
        series_length=800,
        seed=44,
    ),
    _SyntheticSpec(
        name="synthetic_transport/15T",
        domain="Transport",
        frequency="15T",
        num_variates=5,
        terms=("short", "medium", "long"),
        n_series=20,
        series_length=6000,
        seed=55,
    ),
    _SyntheticSpec(
        name="synthetic_cloudops/H",
        domain="Web/CloudOps",
        frequency="H",
        num_variates=2,
        terms=("short", "medium"),
        n_series=30,
        series_length=4000,
        seed=66,
    ),
)


class SyntheticDataSource:
    """In-memory streaming source backed by deterministic synthetic series."""

    def __init__(self, specs: tuple[_SyntheticSpec, ...] | None = None):
        self._specs = {spec.name: spec for spec in (specs or DEFAULT_SYNTHETIC_SPECS)}

    def list_datasets(self) -> list[str]:
        return sorted(self._specs.keys())

    def get_metadata(self, name: str) -> DatasetMetadata:
        spec = self._require_spec(name)
        return DatasetMetadata(
            name=spec.name,
            domain=spec.domain,
            frequency=spec.frequency,
            num_variates=spec.num_variates,
            terms=spec.terms,
            source_type="synthetic",
        )

    def stream(self, name: str) -> Iterator[TimeSeriesRecord]:
        spec = self._require_spec(name)
        freq = pd.tseries.frequencies.to_offset(spec.frequency)
        start = pd.Timestamp("2020-01-01")

        for series_idx in range(spec.n_series):
            seed = int(
                hashlib.sha256(f"{spec.seed}:{series_idx}".encode()).hexdigest()[:8],
                16,
            )
            rng = np.random.default_rng(seed)
            length = spec.series_length + series_idx % 7

            t = np.arange(length, dtype=np.float64)
            seasonal_period = max(2, min(24, length // 8))
            seasonal = np.sin(2 * np.pi * t / seasonal_period)
            trend = 0.02 * t + rng.normal(0, 0.5)
            noise = rng.normal(0, 0.3, size=length)

            if spec.num_variates == 1:
                target = trend + seasonal + noise
            else:
                target = np.stack(
                    [
                        trend
                        + (idx + 1) * 0.1 * seasonal
                        + rng.normal(0, 0.25, size=length)
                        for idx in range(spec.num_variates)
                    ],
                    axis=0,
                )

            yield TimeSeriesRecord(
                item_id=f"{spec.name.replace('/', '_')}_{series_idx:04d}",
                target=target.astype(np.float32),
                start=str(pd.Period(start, freq=freq)),
                freq=spec.frequency,
            )

    def _require_spec(self, name: str) -> _SyntheticSpec:
        if name not in self._specs:
            raise KeyError(f"Unknown synthetic dataset: {name}")
        return self._specs[name]
