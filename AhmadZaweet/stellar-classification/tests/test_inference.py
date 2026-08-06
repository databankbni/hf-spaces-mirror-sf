from pathlib import Path

import pandas as pd
import pytest

from src.inference import StellarPredictor
from src.utils import load_config


@pytest.fixture
def config():
    return load_config("config/config.yaml")


@pytest.fixture(scope="session")
def ensure_onnx_model():
    onnx_path = Path("models/LGBMClassifier.onnx")
    if not onnx_path.exists():
        from scripts.export_onnx import export

        export(Path("models/LGBMClassifier.bz2"), onnx_path, n_features=5)


@pytest.mark.parametrize("engine", ["onnx", "lightgbm"])
def test_predict_both_engines(engine, config, ensure_onnx_model):
    config["model"]["engine"] = engine
    predictor = StellarPredictor(config)
    sample = pd.DataFrame({"g": [20.0], "r": [19.0], "i": [18.5], "z": [18.0], "redshift": [0.05]})
    result = predictor.predict(sample)
    assert result == ["QSO"]


@pytest.mark.parametrize("engine", ["onnx", "lightgbm"])
def test_predict_all_classes(engine, config, ensure_onnx_model):
    config["model"]["engine"] = engine
    predictor = StellarPredictor(config)
    samples = pd.DataFrame(
        {
            "g": [20.0, 18.0, 17.0],
            "r": [19.0, 17.0, 16.0],
            "i": [18.5, 16.5, 15.5],
            "z": [18.0, 16.0, 15.0],
            "redshift": [0.05, 0.001, 0.1],
        }
    )
    result = predictor.predict(samples)
    assert len(result) == 3
    assert all(r in ("GALAXY", "STAR", "QSO") for r in result)


@pytest.mark.parametrize("engine", ["onnx", "lightgbm"])
def test_predict_dict_input(engine, config, ensure_onnx_model):
    config["model"]["engine"] = engine
    predictor = StellarPredictor(config)
    result = predictor.predict({"g": 20.0, "r": 19.0, "i": 18.5, "z": 18.0, "redshift": 0.05})
    assert isinstance(result, list)
    assert len(result) == 1
    assert result[0] in ("GALAXY", "STAR", "QSO")
