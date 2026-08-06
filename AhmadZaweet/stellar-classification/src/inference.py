"""Inference engine for stellar object classification.

This module provides the core prediction logic for classifying celestial objects into
GALAXY, STAR, or QSO. it supports multiple backends (ONNX and LightGBM) to balance
between deployment speed and research flexibility.

The main interface is the `StellarPredictor` class, which handles data validation,
column reordering, and backend dispatching.
"""

import logging
from typing import Any, cast

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


class _LightGbmBackend:
    """Private backend implementation using native LightGBM.

    This engine is typically used for research or local development as it requires
    the full LightGBM stack and associated dev dependencies.

    Attributes:
        model: The loaded LightGBM classifier object.
    """

    def __init__(self, config: dict[str, Any]) -> None:
        """Initialises the LightGBM backend.

        Args:
            config: Configuration dictionary containing model paths.

        Raises:
            FileNotFoundError: If the .bz2 model file is missing.
        """
        import joblib  # lazy — only imported when this backend is selected

        path = config["model"]["path"]
        try:
            self.model = joblib.load(path)
            logger.info(f"LightGBM model loaded from {path}")
        except FileNotFoundError as e:
            raise FileNotFoundError(
                f"LightGBM model not found at {path}. "
                "This engine requires `pip install -r requirements-dev.txt`."
            ) from e

    def predict(self, X: pd.DataFrame) -> np.ndarray[Any, np.dtype[Any]]:
        """Performs class prediction.

        Args:
            X: Preprocessed feature DataFrame.

        Returns:
            Array of numeric class indices.
        """
        preds = self.model.predict(X)
        return cast(np.ndarray[Any, np.dtype[Any]], preds)

    def predict_proba(
        self, X: pd.DataFrame
    ) -> tuple[np.ndarray[Any, np.dtype[Any]], list[dict[int, float]]]:
        """Performs class prediction with probabilities.

        Args:
            X: Preprocessed feature DataFrame.

        Returns:
            A tuple containing:
                - Array of numeric class indices.
                - List of dictionaries mapping class indices to probabilities.
        """
        labels = self.model.predict(X)
        proba_array = self.model.predict_proba(X)
        proba = [{i: float(p) for i, p in enumerate(row)} for row in proba_array]
        return cast(np.ndarray[Any, np.dtype[Any]], labels), proba


class _OnnxBackend:
    """Private backend implementation using ONNX Runtime.

    This engine is optimized for production deployment, offering faster cold starts
    and a significantly smaller dependency footprint compared to LightGBM.

    Attributes:
        session: The ONNX Runtime inference session.
    """

    def __init__(self, config: dict[str, Any]) -> None:
        """Initialises the ONNX backend.

        Args:
            config: Configuration dictionary containing ONNX model paths.

        Raises:
            FileNotFoundError: If the .onnx model file is missing.
        """
        from pathlib import Path

        import onnxruntime as ort

        path = config["model"]["onnx_path"]
        if not Path(path).exists():
            raise FileNotFoundError(
                f"ONNX model not found at {path}. Run `make export-onnx` to generate it."
            )
        self.session = ort.InferenceSession(path, providers=["CPUExecutionProvider"])
        logger.info(f"ONNX model loaded from {path}")

    def predict(self, X: pd.DataFrame) -> np.ndarray[Any, np.dtype[Any]]:
        """Performs class prediction.

        Args:
            X: Preprocessed feature DataFrame.

        Returns:
            Array of numeric class indices.
        """
        arr = X.to_numpy(dtype=np.float32)
        label, _proba = self.session.run(None, {"input": arr})
        return cast(np.ndarray[Any, np.dtype[Any]], label)

    def predict_proba(
        self, X: pd.DataFrame
    ) -> tuple[np.ndarray[Any, np.dtype[Any]], list[dict[int, float]]]:
        """Performs class prediction with probabilities.

        Args:
            X: Preprocessed feature DataFrame.

        Returns:
            A tuple containing:
                - Array of numeric class indices.
                - List of dictionaries mapping class indices to probabilities.
        """
        arr = X.to_numpy(dtype=np.float32)
        label, proba = self.session.run(None, {"input": arr})
        # ONNX may return a 2D ndarray (no ZipMap) or a list of dicts.
        # Normalise to list-of-dicts keyed by class index.
        if isinstance(proba, np.ndarray):
            proba_list = [{i: float(p) for i, p in enumerate(row)} for row in proba]
        else:
            proba_list = cast(list[dict[int, float]], proba)

        return cast(np.ndarray[Any, np.dtype[Any]], label), proba_list


class StellarPredictor:
    """High-level interface for stellar object classification.

    This class provides a unified API for performing inference regardless of the
    underlying backend. it handles column ordering based on the project
    configuration and maps numeric predictions back to human-readable labels.

    Attributes:
        config: The project configuration dictionary.
        mapping: Mapping from numeric class indices to string labels.
    """

    def __init__(self, config: dict[str, Any]) -> None:
        """Initialises the predictor with the specified configuration.

        Args:
            config: Configuration dictionary. The backend is selected via
                `config["model"]["engine"]` (defaults to "onnx").
        """
        self.config = config
        self.mapping: dict[int, str] = {
            v: k for k, v in config["preprocessing"]["numeric_mapping"].items()
        }
        engine = config["model"].get("engine", "onnx")
        self._backend: _LightGbmBackend | _OnnxBackend = (
            _LightGbmBackend(config) if engine == "lightgbm" else _OnnxBackend(config)
        )

    def predict(self, data: dict[str, float] | pd.DataFrame) -> list[str]:
        """Predicts the classes for the given input data.

        Args:
            data: Input features. Can be a single sample dictionary or a
                pandas DataFrame for batch processing.

        Returns:
            List of string labels (e.g., ["GALAXY", "STAR"]).
        """
        if isinstance(data, dict):
            data = pd.DataFrame([data])
        data = data[self.config["features"]]
        logger.info("Performing prediction...")
        preds = self._backend.predict(data)
        results: list[str] = [self.mapping.get(int(p), "Unknown") for p in preds]
        logger.info(f"Predictions completed: {results}")
        return results

    def predict_with_proba(
        self, data: dict[str, float] | pd.DataFrame
    ) -> tuple[list[str], list[dict[str, float]]]:
        """Runs inference and returns labels with per-class probabilities.

        Args:
            data: Input features. Can be a single sample dictionary or a
                pandas DataFrame for batch processing.

        Returns:
            A tuple containing:
                - List of string labels.
                - List of dictionaries mapping string labels to confidence scores.
        """
        if isinstance(data, dict):
            data = pd.DataFrame([data])
        data = data[self.config["features"]]
        logger.info("Performing prediction with probabilities...")
        labels, proba_maps = self._backend.predict_proba(data)
        results: list[str] = [self.mapping.get(int(p), "Unknown") for p in labels]
        proba_results: list[dict[str, float]] = [
            {self.mapping.get(int(k), "Unknown"): round(float(v), 4) for k, v in pm.items()}
            for pm in proba_maps
        ]
        logger.info(f"Predictions completed: {results}")
        return results, proba_results
