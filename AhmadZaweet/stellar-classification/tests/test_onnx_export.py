from pathlib import Path

import pytest


@pytest.mark.slow
def test_export_and_parity(tmp_path):
    from scripts.export_onnx import export, verify_parity

    onnx_path = tmp_path / "model.onnx"
    export(Path("models/LGBMClassifier.bz2"), onnx_path, n_features=5)
    verify_parity(Path("models/LGBMClassifier.bz2"), onnx_path)
