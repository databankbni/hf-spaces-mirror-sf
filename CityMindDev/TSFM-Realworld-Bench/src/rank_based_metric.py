from __future__ import annotations

from typing import Dict, Sequence, Tuple

import numpy as np
import pandas as pd


def expected_score(rating_a: float, rating_b: float) -> float:
    return 1.0 / (1.0 + 10 ** ((rating_b - rating_a) / 400.0))


def update_ratings(rating_a: float, rating_b: float, score_a: float, k_factor: float) -> Tuple[float, float]:
    expected_a = expected_score(rating_a, rating_b)
    expected_b = expected_score(rating_b, rating_a)
    score_b = 1.0 - score_a
    return (
        rating_a + k_factor * (score_a - expected_a),
        rating_b + k_factor * (score_b - expected_b),
    )


def calculate_elo(
    df_long: pd.DataFrame,
    initial_rating: int = 1000,
    k_factor: float = 32,
    tie_epsilon: float = 0.0,
) -> Dict[str, float]:
    required = {"dataset", "model", "score"}
    missing = required - set(df_long.columns)
    if missing:
        raise ValueError(f"df_long is missing columns: {sorted(missing)}")

    clean = df_long.loc[:, ["dataset", "model", "score"]].copy()
    clean["score"] = pd.to_numeric(clean["score"], errors="coerce")
    clean = clean.dropna(subset=["dataset", "model"])

    models = sorted(clean["model"].astype(str).unique())
    ratings = {model: float(initial_rating) for model in models}

    for dataset in sorted(clean["dataset"].astype(str).unique()):
        sub = clean[clean["dataset"].astype(str) == dataset].dropna(subset=["score"])
        scores = sub.groupby("model")["score"].mean()
        present_models = sorted(str(model) for model in scores.index)
        for idx, model_a in enumerate(present_models):
            for model_b in present_models[idx + 1 :]:
                score_a_value = float(scores.loc[model_a])
                score_b_value = float(scores.loc[model_b])
                if score_a_value > score_b_value + tie_epsilon:
                    match_score_a = 1.0
                elif score_b_value > score_a_value + tie_epsilon:
                    match_score_a = 0.0
                else:
                    match_score_a = 0.5

                rating_a, rating_b = update_ratings(
                    ratings[model_a],
                    ratings[model_b],
                    match_score_a,
                    k_factor,
                )
                ratings[model_a] = rating_a
                ratings[model_b] = rating_b

    return ratings


def compute_rank_score(
    df: pd.DataFrame,
    metric_columns: Sequence[str],
    group_columns: Sequence[str] = ("dataset",),
    *,
    initial_rating: int = 1000,
    k_factor: float = 32,
) -> pd.Series:
    required = {"model", *group_columns, *metric_columns}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"df is missing columns: {sorted(missing)}")

    work = df.loc[:, ["model", *group_columns, *metric_columns]].copy()
    for metric in metric_columns:
        work[metric] = pd.to_numeric(work[metric], errors="coerce")
        work[f"__rank_{metric}"] = work.groupby(list(group_columns))[metric].rank(
            method="average",
            ascending=True,
        )

    rank_cols = [f"__rank_{metric}" for metric in metric_columns]
    work["score"] = -work[rank_cols].mean(axis=1, skipna=True)
    work = work.dropna(subset=["score"])
    work["dataset"] = work.loc[:, list(group_columns)].astype(str).agg("::".join, axis=1)

    ratings = calculate_elo(
        work.loc[:, ["dataset", "model", "score"]],
        initial_rating=initial_rating,
        k_factor=k_factor,
    )
    return pd.Series(ratings, name="RankScore")
