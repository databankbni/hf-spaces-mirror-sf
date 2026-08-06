from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator, List, Optional

import numpy as np
from gluonts.dataset import Dataset as GluonDataset
from gluonts.model import Forecast
from gluonts.model.forecast import QuantileForecast
from gluonts.model.predictor import RepresentablePredictor


@dataclass
class _ForecastConfig:
    quantile_levels: Optional[List[float]]
    forecast_keys: List[str]
    intervals: Optional[List[int]]

    @classmethod
    def from_quantiles(cls, quantile_levels: Optional[List[float]]):
        forecast_keys = ["mean"]
        intervals = None
        if not quantile_levels:
            return cls(quantile_levels=None, forecast_keys=forecast_keys, intervals=intervals)

        intervals = sorted(
            {
                round(200 * (max(q, 1 - q) - 0.5))
                for q in quantile_levels
            }
        )
        forecast_keys = ["mean"] + [str(q) for q in quantile_levels]
        return cls(
            quantile_levels=quantile_levels,
            forecast_keys=forecast_keys,
            intervals=intervals,
        )


class SeasonalNaivePredictor(RepresentablePredictor):
    """Lightweight seasonal naive baseline for pipeline smoke tests."""

    def __init__(
        self,
        prediction_length: int,
        season_length: int = 1,
        quantile_levels: Optional[List[float]] = None,
    ):
        super().__init__(prediction_length=prediction_length)
        self.season_length = max(1, season_length)
        self.config = _ForecastConfig.from_quantiles(quantile_levels)

    def predict(self, dataset: GluonDataset, **kwargs) -> Iterator[Forecast]:
        for entry in dataset:
            target = np.asarray(entry["target"], dtype=np.float64)
            univariate = target.ndim == 1
            if univariate:
                working = target.reshape(1, -1)
            else:
                working = target

            history = working[:, -self.season_length :]
            tiled = np.tile(
                history, (1, int(np.ceil(self.prediction_length / self.season_length)))
            )
            mean = tiled[:, : self.prediction_length]
            if univariate:
                mean = mean[0]

            arrays = [mean]
            if self.config.quantile_levels:
                for q in self.config.quantile_levels:
                    if q <= 0.5:
                        arrays.append(mean * (1 - (0.5 - q) * 0.05))
                    else:
                        arrays.append(mean * (1 + (q - 0.5) * 0.05))

            forecast_arrays = np.stack(arrays, axis=0)

            yield QuantileForecast(
                forecast_arrays=forecast_arrays,
                forecast_keys=self.config.forecast_keys,
                start_date=entry["start"],
                item_id=entry["item_id"],
            )
