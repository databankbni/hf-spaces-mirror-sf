"""Convert the trained LightGBM classifier to ONNX format."""

import argparse
from pathlib import Path

import joblib
import numpy as np
import onnxruntime as ort
from lightgbm import LGBMClassifier
from onnxmltools.convert.lightgbm.operator_converters.LightGbm import convert_lightgbm
from skl2onnx import convert_sklearn, update_registered_converter
from skl2onnx.common.data_types import FloatTensorType
from skl2onnx.common.shape_calculator import calculate_linear_classifier_output_shapes

from src.utils import load_config, setup_logging

logger = setup_logging()


def export(model_path: Path, onnx_path: Path, n_features: int) -> None:
    model: LGBMClassifier = joblib.load(model_path)
    logger.info(f"Loaded {type(model).__name__} from {model_path}")

    update_registered_converter(
        LGBMClassifier,
        "LightGbmLGBMClassifier",
        calculate_linear_classifier_output_shapes,
        convert_lightgbm,
        options={"nocl": [True, False], "zipmap": [True, False, "columns"]},
    )

    initial_types = [("input", FloatTensorType([None, n_features]))]
    onnx_model = convert_sklearn(
        model,
        initial_types=initial_types,
        target_opset={"": 18, "ai.onnx.ml": 3},
        options={id(model): {"zipmap": False}},
    )

    onnx_path.parent.mkdir(parents=True, exist_ok=True)
    onnx_path.write_bytes(onnx_model.SerializeToString())
    logger.info(f"Saved ONNX model to {onnx_path} ({onnx_path.stat().st_size / 1024:.1f} KB)")


def verify_parity(model_path: Path, onnx_path: Path, n_samples: int = 32) -> None:
    """Sanity check: predictions on random inputs must match within float tolerance."""
    rng = np.random.default_rng(0)
    X = rng.uniform(low=[10, 10, 10, 10, 0], high=[22, 22, 22, 22, 5], size=(n_samples, 5))
    X = X.astype(np.float32)

    lgbm = joblib.load(model_path)
    lgbm_preds = lgbm.predict(X)

    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    onnx_label, _onnx_proba = sess.run(None, {"input": X})

    mismatches = (lgbm_preds != onnx_label).sum()
    if mismatches:
        raise SystemExit(f"Parity check FAILED: {mismatches}/{n_samples} predictions diverged")
    logger.info(f"Parity OK: {n_samples}/{n_samples} predictions match")


def main() -> None:
    parser = argparse.ArgumentParser(description="Export LightGBM model to ONNX")
    parser.add_argument("--config", default="config/config.yaml")
    parser.add_argument("--skip-verify", action="store_true")
    args = parser.parse_args()

    config = load_config(args.config)
    src = Path(config["model"]["path"])
    dst = Path(config["model"].get("onnx_path", "models/LGBMClassifier.onnx"))
    n_features = len(config["features"])

    export(src, dst, n_features)
    if not args.skip_verify:
        verify_parity(src, dst)


if __name__ == "__main__":
    main()
