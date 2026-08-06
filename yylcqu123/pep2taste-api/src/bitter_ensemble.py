from __future__ import annotations

import importlib.util
import json
import os
import re
from pathlib import Path
from threading import Lock
from typing import Any

import joblib
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

from src.preprocessing import clean_sequence, validate_sequence


APP_DIR = Path(__file__).resolve().parents[1]
MODEL_DIR = APP_DIR / "models" / "bitter" / "bitter_stacking"
ARTIFACT_DIR = MODEL_DIR / "model_artifacts"
FEATURE_DIR = MODEL_DIR / "feature_config"
METRIC_DIR = MODEL_DIR / "metrics"

CANONICAL_AA = "ACDEFGHIKLMNPQRSTVWY"
QSORDER_AA = "ARNDCQEGHILKMFPSTWYV"
FP_SIZE = 1024
FCFP4_RADIUS = 2
N_SPLITS = 5
DEFAULT_PLM_BATCH_SIZE = 32

BITTER_METHODS = {
    "AA_LGBM": "AA_LGBM",
    "FP_CatBoost": "FP_CatBoost",
    "ESM2_t33_MLP": "ESM2_t33_MLP",
    "Bitter_Stacking": "Bitter_Stacking",
}
DEFAULT_BITTER_METHOD = "Bitter_Stacking"

SCHNEIDER_WREDE_TABLE = """
Name A C D E F G H I K L M N P Q R S T V W Y
A 0 0.112 0.819 0.827 0.54 0.208 0.696 0.407 0.891 0.406 0.379 0.318 0.191 0.372 1 0.094 0.22 0.273 0.739 0.552
C 0.114 0 0.847 0.838 0.437 0.32 0.66 0.304 0.887 0.301 0.277 0.324 0.157 0.341 1 0.176 0.233 0.167 0.639 0.457
D 0.729 0.742 0 0.124 0.924 0.697 0.435 0.847 0.249 0.841 0.819 0.56 0.657 0.584 0.295 0.667 0.649 0.797 1 0.836
E 0.79 0.788 0.133 0 0.932 0.779 0.406 0.86 0.143 0.854 0.83 0.599 0.688 0.598 0.234 0.726 0.682 0.824 1 0.837
F 0.508 0.405 0.977 0.918 0 0.69 0.663 0.128 0.903 0.131 0.169 0.541 0.42 0.459 1 0.548 0.499 0.252 0.207 0.179
G 0.206 0.312 0.776 0.807 0.727 0 0.769 0.592 0.894 0.591 0.557 0.381 0.323 0.467 1 0.158 0.272 0.464 0.923 0.728
H 0.896 0.836 0.629 0.547 0.907 1 0 0.848 0.566 0.842 0.825 0.754 0.777 0.716 0.697 0.865 0.834 0.831 0.981 0.821
I 0.403 0.296 0.942 0.891 0.134 0.592 0.652 0 0.892 0.013 0.057 0.457 0.311 0.383 1 0.443 0.396 0.133 0.339 0.213
K 0.889 0.871 0.279 0.149 0.957 0.9 0.438 0.899 0 0.892 0.871 0.667 0.757 0.639 0.154 0.825 0.759 0.882 1 0.848
L 0.405 0.296 0.944 0.892 0.139 0.596 0.653 0.013 0.893 0 0.062 0.452 0.309 0.376 1 0.443 0.397 0.133 0.341 0.205
M 0.383 0.276 0.932 0.879 0.182 0.569 0.648 0.058 0.884 0.062 0 0.447 0.285 0.372 1 0.417 0.358 0.12 0.391 0.255
N 0.424 0.425 0.838 0.835 0.766 0.512 0.78 0.615 0.891 0.603 0.588 0 0.266 0.175 1 0.361 0.368 0.503 0.945 0.641
P 0.22 0.179 0.852 0.831 0.515 0.376 0.696 0.363 0.875 0.357 0.326 0.231 0 0.228 1 0.196 0.161 0.244 0.72 0.481
Q 0.512 0.462 0.903 0.861 0.671 0.648 0.765 0.532 0.881 0.518 0.505 0.181 0.272 0 1 0.461 0.389 0.464 0.831 0.522
R 0.919 0.905 0.305 0.225 0.977 0.928 0.498 0.929 0.141 0.92 0.908 0.69 0.796 0.668 0 0.86 0.808 0.914 1 0.859
S 0.1 0.185 0.801 0.812 0.622 0.17 0.718 0.478 0.883 0.474 0.44 0.289 0.181 0.358 1 0 0.174 0.342 0.827 0.615
T 0.251 0.261 0.83 0.812 0.604 0.312 0.737 0.455 0.866 0.453 0.403 0.315 0.159 0.322 1 0.185 0 0.345 0.816 0.596
V 0.275 0.165 0.9 0.867 0.269 0.471 0.649 0.135 0.889 0.134 0.12 0.38 0.212 0.339 1 0.322 0.305 0 0.472 0.31
W 0.658 0.56 1 0.931 0.196 0.829 0.678 0.305 0.892 0.304 0.344 0.631 0.555 0.538 0.968 0.689 0.638 0.418 0 0.204
Y 0.587 0.478 1 0.932 0.202 0.782 0.678 0.23 0.904 0.219 0.268 0.512 0.444 0.404 0.995 0.612 0.557 0.328 0.244 0
"""

GRANTHAM_TABLE = """
Name A R N D C Q E G H I L K M F P S T W Y V
A 0 112 111 126 195 91 107 60 86 94 96 106 84 113 27 99 58 148 112 64
R 112 0 86 96 180 43 54 125 29 97 102 26 91 97 103 110 71 101 77 96
N 111 86 0 23 139 46 42 80 68 149 153 94 142 158 91 46 65 174 143 133
D 126 96 23 0 154 61 45 94 81 168 172 101 160 177 108 65 85 181 160 152
C 195 180 139 154 0 154 170 159 174 198 198 202 196 205 169 112 149 215 194 192
Q 91 43 46 61 154 0 29 87 24 109 113 53 101 116 76 68 42 130 99 96
E 107 54 42 45 170 29 0 98 40 134 138 56 126 140 93 80 65 152 122 121
G 60 125 80 94 159 87 98 0 98 135 138 127 127 153 42 56 59 184 147 109
H 86 29 68 81 174 24 40 98 0 94 99 32 87 100 77 89 47 115 83 84
I 94 97 149 168 198 109 134 135 94 0 5 102 10 21 95 142 89 61 33 29
L 96 102 153 172 198 113 138 138 99 5 0 107 15 22 98 145 92 61 36 32
K 106 26 94 101 202 53 56 127 32 102 107 0 95 102 103 121 78 110 85 97
M 84 91 142 160 196 101 126 127 87 10 15 95 0 28 87 135 81 67 36 21
F 113 97 158 177 205 116 140 153 100 21 22 102 28 0 114 155 103 40 22 50
P 27 103 91 108 169 76 93 42 77 95 98 103 87 114 0 74 38 147 110 68
S 99 110 46 65 112 68 80 56 89 142 145 121 135 155 74 0 58 177 144 124
T 58 71 65 85 149 42 65 59 47 89 92 78 81 103 38 58 0 128 92 69
W 148 101 174 181 215 130 152 184 115 61 61 110 67 40 147 177 128 0 37 88
Y 112 77 143 160 194 99 122 147 83 33 36 85 36 22 110 144 92 37 0 55
V 64 96 133 152 192 96 121 109 84 29 32 97 21 50 68 124 69 88 55 0
"""


class ESM2MeanMLP(nn.Module):
    def __init__(self, input_dim: int, dropout: float) -> None:
        super().__init__()
        self.encoder = nn.Sequential(
            nn.Dropout(dropout),
            nn.Linear(input_dim, 128),
            nn.LayerNorm(128),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(128, 64),
            nn.LayerNorm(64),
            nn.GELU(),
        )
        self.classifier = nn.Linear(64, 2)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.classifier(self.encoder(x))


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def _path_from_env(name: str, default: Path) -> Path:
    return Path(os.getenv(name, str(default))).expanduser().resolve()


def _normalise_bitter_method(method: str | None) -> str:
    if method is None or str(method).strip() == "":
        return DEFAULT_BITTER_METHOD
    key = str(method).strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "aa": "AA_LGBM",
        "aa_lgbm": "AA_LGBM",
        "lgbm": "AA_LGBM",
        "fp": "FP_CatBoost",
        "fp_catboost": "FP_CatBoost",
        "catboost": "FP_CatBoost",
        "esm2": "ESM2_t33_MLP",
        "esm2_t33": "ESM2_t33_MLP",
        "esm2_t33_mlp": "ESM2_t33_MLP",
        "esm2_t33_mlp_model": "ESM2_t33_MLP",
        "plm": "ESM2_t33_MLP",
        "aa_descriptors_lgbm": "AA_LGBM",
        "aa_descriptor_lgbm": "AA_LGBM",
        "molecular_fingerprint_catboost": "FP_CatBoost",
        "bitter": "Bitter_Stacking",
        "bitter_fusion": "Bitter_Stacking",
        "bitter_stacking": "Bitter_Stacking",
        "bitter_stacking_lr": "Bitter_Stacking",
        "stacking": "Bitter_Stacking",
        "stacking_lr": "Bitter_Stacking",
        "auto": "Bitter_Stacking",
    }
    if key not in aliases:
        raise ValueError(
            "Unsupported bitter method. Use ESM2_t33_MLP, AA_LGBM, FP_CatBoost, or Bitter_Stacking."
        )
    return aliases[key]


def _dependency_status() -> dict[str, str]:
    packages = {
        "transformers": "transformers",
        "catboost": "catboost",
        "lightgbm": "lightgbm",
        "rdkit": "rdkit",
        "aaindex": "aaindex",
        "torch": "torch",
        "sklearn": "sklearn",
        "joblib": "joblib",
    }
    return {
        label: "ok" if importlib.util.find_spec(module_name) is not None else "missing"
        for label, module_name in packages.items()
    }


def _torch_load(path: Path, map_location: str | torch.device = "cpu") -> Any:
    if not path.exists():
        raise FileNotFoundError(f"Missing checkpoint: {path}")
    try:
        return torch.load(path, map_location=map_location, weights_only=False)
    except TypeError:
        return torch.load(path, map_location=map_location)


def _parse_distance_table(table_text: str, row_order: str, column_order: str) -> np.ndarray:
    from io import StringIO

    frame = pd.read_csv(StringIO(table_text.strip()), sep=r"\s+", engine="python")
    frame = frame.set_index("Name")
    return frame.loc[list(row_order), list(column_order)].to_numpy(dtype=np.float64)


def _make_lightgbm_safe_feature_names(names: list[str]) -> list[str]:
    safe_names = []
    used: set[str] = set()
    for idx, name in enumerate(names):
        base_name = re.sub(r"[^A-Za-z0-9_]+", "_", name).strip("_") or f"feature_{idx:04d}"
        safe_name = base_name
        suffix = 1
        while safe_name in used:
            safe_name = f"{base_name}_{suffix}"
            suffix += 1
        used.add(safe_name)
        safe_names.append(safe_name)
    return safe_names


def _as_feature_frame(x: np.ndarray, feature_names: list[str]) -> pd.DataFrame:
    return pd.DataFrame(x, columns=feature_names)


def _extract_aac(sequences: list[str]) -> np.ndarray:
    aa_to_index = {aa: idx for idx, aa in enumerate(CANONICAL_AA)}
    matrix = np.zeros((len(sequences), len(CANONICAL_AA)), dtype=np.float32)
    for row_idx, sequence in enumerate(sequences):
        for aa in sequence:
            matrix[row_idx, aa_to_index[aa]] += 1.0
        matrix[row_idx] /= float(len(sequence))
    return matrix


def _extract_dde(sequences: list[str]) -> np.ndarray:
    codon_counts = {
        "A": 4, "C": 2, "D": 2, "E": 2, "F": 2, "G": 4, "H": 2, "I": 3, "K": 2, "L": 6,
        "M": 1, "N": 2, "P": 4, "Q": 2, "R": 6, "S": 6, "T": 4, "V": 4, "W": 1, "Y": 2,
    }
    dipeptides = [aa1 + aa2 for aa1 in CANONICAL_AA for aa2 in CANONICAL_AA]
    aa_to_index = {aa: idx for idx, aa in enumerate(CANONICAL_AA)}
    tm = np.asarray(
        [(codon_counts[pair[0]] / 61.0) * (codon_counts[pair[1]] / 61.0) for pair in dipeptides],
        dtype=np.float64,
    )
    matrix = np.zeros((len(sequences), len(dipeptides)), dtype=np.float64)
    for row_idx, sequence in enumerate(sequences):
        counts = np.zeros(len(dipeptides), dtype=np.float64)
        for pos in range(len(sequence) - 1):
            pair_idx = aa_to_index[sequence[pos]] * 20 + aa_to_index[sequence[pos + 1]]
            counts[pair_idx] += 1.0
        freq = counts / counts.sum()
        tv = tm * (1.0 - tm) / float(len(sequence) - 1)
        matrix[row_idx] = (freq - tm) / np.sqrt(tv)
    return matrix.astype(np.float32)


def _extract_qsorder(sequences: list[str], nlag: int, weight: float) -> np.ndarray:
    sw_distance = _parse_distance_table(SCHNEIDER_WREDE_TABLE, CANONICAL_AA, CANONICAL_AA)
    grantham_distance = _parse_distance_table(GRANTHAM_TABLE, QSORDER_AA, QSORDER_AA)
    sw_index = {aa: idx for idx, aa in enumerate(CANONICAL_AA)}
    grantham_index = {aa: idx for idx, aa in enumerate(QSORDER_AA)}
    output = np.zeros((len(sequences), 40 + 2 * nlag), dtype=np.float64)
    for row_idx, sequence in enumerate(sequences):
        sw_order = []
        grantham_order = []
        for lag in range(1, nlag + 1):
            sw_order.append(
                sum(
                    sw_distance[sw_index[sequence[pos]], sw_index[sequence[pos + lag]]] ** 2
                    for pos in range(len(sequence) - lag)
                )
            )
            grantham_order.append(
                sum(
                    grantham_distance[grantham_index[sequence[pos]], grantham_index[sequence[pos + lag]]] ** 2
                    for pos in range(len(sequence) - lag)
                )
            )
        sw_denominator = 1.0 + weight * sum(sw_order)
        grantham_denominator = 1.0 + weight * sum(grantham_order)
        counts = {aa: sequence.count(aa) for aa in QSORDER_AA}
        values = []
        values.extend(counts[aa] / sw_denominator for aa in QSORDER_AA)
        values.extend(counts[aa] / grantham_denominator for aa in QSORDER_AA)
        values.extend((weight * value) / sw_denominator for value in sw_order)
        values.extend((weight * value) / grantham_denominator for value in grantham_order)
        output[row_idx] = np.asarray(values, dtype=np.float64)
    return output.astype(np.float32)


def _load_aaindex_table(record_codes_path: Path) -> pd.DataFrame:
    if importlib.util.find_spec("aaindex") is None:
        raise ImportError("AAindex1 extraction requires the aaindex package.")
    from aaindex import aaindex1

    codes = [str(code) for code in np.load(record_codes_path, allow_pickle=True).tolist()]
    rows = []
    for code in codes:
        values = {str(key).upper(): value for key, value in dict(aaindex1.values(code)).items()}
        rows.append({aa: values.get(aa) for aa in CANONICAL_AA})
    table = pd.DataFrame(rows, index=codes, columns=list(CANONICAL_AA)).apply(pd.to_numeric, errors="coerce")
    bad_codes = table.index[table.isna().any(axis=1)].tolist()
    if bad_codes:
        raise ValueError(f"AAindex records contain missing values: {bad_codes[:10]}")
    return table


def _extract_aaindex_mean(sequences: list[str], aaindex_table: pd.DataFrame) -> np.ndarray:
    aa_to_index = {aa: idx for idx, aa in enumerate(CANONICAL_AA)}
    property_matrix = aaindex_table.to_numpy(dtype=np.float64)
    matrix = np.zeros((len(sequences), property_matrix.shape[0]), dtype=np.float64)
    for row_idx, sequence in enumerate(sequences):
        residue_indices = np.asarray([aa_to_index[aa] for aa in sequence], dtype=np.int64)
        matrix[row_idx] = property_matrix[:, residue_indices].mean(axis=1)
    return matrix.astype(np.float32)


def _make_tensor_loader(x: np.ndarray, batch_size: int) -> DataLoader:
    dataset = TensorDataset(torch.as_tensor(x, dtype=torch.float32))
    return DataLoader(dataset, batch_size=int(batch_size), shuffle=False, num_workers=0)


class BitterFusionStackingModel:
    """Lightweight inference wrapper for the five-fold COMBO_037 Bitter-Stacking package."""

    def __init__(self) -> None:
        self.model_dir = _path_from_env("BITTER_MODEL_DIR", MODEL_DIR)
        self.artifact_dir = self.model_dir / "model_artifacts"
        self.feature_dir = self.model_dir / "feature_config"
        self.metric_dir = self.model_dir / "metrics"
        self.device = torch.device(
            "cuda" if torch.cuda.is_available() and not _env_bool("BITTER_FORCE_CPU", False) else "cpu"
        )
        self.esm2_name = os.getenv("BITTER_ESM2_PRETRAINED_NAME", "facebook/esm2_t33_650M_UR50D")
        self.esm2_batch_size = int(os.getenv("BITTER_ESM2_BATCH_SIZE", "4"))
        self.mlp_batch_size_override = os.getenv("BITTER_MLP_BATCH_SIZE")

        self.manifest = self._load_manifest()
        self.n_splits = int(self.manifest.get("n_splits", N_SPLITS))
        plm_config = self.manifest.get("configs", {}).get("PLM", {})
        self.plm_batch_size = int(self.mlp_batch_size_override or plm_config.get("batch_size", DEFAULT_PLM_BATCH_SIZE))

        self.aa_models = [
            joblib.load(self.artifact_dir / f"aa_lgbm_fold{fold}.joblib")
            for fold in range(1, self.n_splits + 1)
        ]
        self.fp_models = self._load_fp_models()
        self.plm_scalers = [
            joblib.load(self.artifact_dir / f"plm_scaler_fold{fold}.joblib")
            for fold in range(1, self.n_splits + 1)
        ]
        self.meta_model = joblib.load(self.artifact_dir / "meta_linear_svm_plm_aa_fp.joblib")

        self.aa_feature_names = self._load_aa_feature_names()
        metadata_path = self.feature_dir / "aaindex1_metadata.json"
        metadata = json.loads(metadata_path.read_text(encoding="utf-8")) if metadata_path.exists() else {}
        self.qsorder_nlag = int(metadata.get("qsorder_nlag", 1))
        self.qsorder_weight = float(metadata.get("qsorder_weight", 0.1))
        self.aaindex_table = _load_aaindex_table(self.feature_dir / "aaindex1_record_codes.npy")

        self.fp_generator = None
        self.plm_models = None
        self.esm2_tokenizer = None
        self.esm2_model = None
        self._plm_lock = Lock()
        self._esm2_lock = Lock()

    @staticmethod
    def artifacts_status() -> dict[str, Any]:
        files: dict[str, Path] = {
            "meta_linear_svm": ARTIFACT_DIR / "meta_linear_svm_plm_aa_fp.joblib",
            "aa_feature_names": FEATURE_DIR / "aa_feature_names.txt",
            "aaindex_record_codes": FEATURE_DIR / "aaindex1_record_codes.npy",
            "aaindex_metadata": FEATURE_DIR / "aaindex1_metadata.json",
            "manifest": METRIC_DIR / "manifest.json",
            "oof_metrics": METRIC_DIR / "oof_metrics_7.csv",
            "independent_test_metrics": METRIC_DIR / "independent_test_metrics_7.csv",
        }
        for fold in range(1, N_SPLITS + 1):
            files[f"aa_lgbm_fold{fold}"] = ARTIFACT_DIR / f"aa_lgbm_fold{fold}.joblib"
            files[f"fp_catboost_fold{fold}"] = ARTIFACT_DIR / f"fp_catboost_fold{fold}.cbm"
            files[f"plm_mlp_fold{fold}"] = ARTIFACT_DIR / f"plm_mlp_fold{fold}.pt"
            files[f"plm_scaler_fold{fold}"] = ARTIFACT_DIR / f"plm_scaler_fold{fold}.joblib"
        status: dict[str, Any] = {name: "ok" if path.exists() else f"missing: {path}" for name, path in files.items()}
        status["methods"] = list(BITTER_METHODS)
        status["n_splits"] = N_SPLITS
        status["meta_input_order"] = ["ESM2_t33_MLP", "AA_LGBM", "FP_CatBoost"]
        status["esm2_pretrained_name"] = os.getenv("BITTER_ESM2_PRETRAINED_NAME", "facebook/esm2_t33_650M_UR50D")
        status["dependencies"] = _dependency_status()
        return status

    def _load_manifest(self) -> dict[str, Any]:
        manifest_path = self.metric_dir / "manifest.json"
        if not manifest_path.exists():
            return {}
        return json.loads(manifest_path.read_text(encoding="utf-8"))

    def _load_aa_feature_names(self) -> list[str]:
        names_path = self.feature_dir / "aa_feature_names.txt"
        expected_features = int(getattr(self.aa_models[0], "n_features_in_", 0))
        names = [line.strip() for line in names_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        if expected_features and len(names) != expected_features:
            raise ValueError(f"AA feature name count mismatch: {len(names)} != {expected_features}")
        return _make_lightgbm_safe_feature_names(names)

    def _load_fp_models(self) -> list[Any]:
        from catboost import CatBoostClassifier

        models = []
        for fold in range(1, self.n_splits + 1):
            model = CatBoostClassifier()
            model.load_model(str(self.artifact_dir / f"fp_catboost_fold{fold}.cbm"))
            models.append(model)
        return models

    def _load_fp_generator(self):
        if self.fp_generator is None:
            from rdkit.Chem import rdFingerprintGenerator

            self.fp_generator = rdFingerprintGenerator.GetMorganGenerator(
                radius=FCFP4_RADIUS,
                countSimulation=False,
                includeChirality=False,
                useBondTypes=True,
                fpSize=FP_SIZE,
                atomInvariantsGenerator=rdFingerprintGenerator.GetMorganFeatureAtomInvGen(),
            )
        return self.fp_generator

    def _load_plm_mlps(self) -> None:
        if self.plm_models is not None:
            return
        with self._plm_lock:
            if self.plm_models is not None:
                return
            models = []
            for fold in range(1, self.n_splits + 1):
                checkpoint = _torch_load(self.artifact_dir / f"plm_mlp_fold{fold}.pt", map_location=self.device)
                model = ESM2MeanMLP(
                    input_dim=int(checkpoint["input_dim"]),
                    dropout=float(checkpoint.get("dropout", 0.0)),
                )
                model.load_state_dict(checkpoint["state_dict"])
                model.eval().to(self.device)
                models.append(model)
            self.plm_models = models

    def _load_esm2_encoder(self) -> None:
        if self.esm2_model is not None:
            return
        with self._esm2_lock:
            if self.esm2_model is not None:
                return
            from transformers import AutoModel, AutoTokenizer

            tokenizer = AutoTokenizer.from_pretrained(self.esm2_name)
            model = AutoModel.from_pretrained(self.esm2_name)
            model.eval().to(self.device)
            self.esm2_tokenizer = tokenizer
            self.esm2_model = model

    def _extract_aa_matrix(self, sequences: list[str]) -> np.ndarray:
        x_aac = _extract_aac(sequences)
        x_qsorder = _extract_qsorder(sequences, self.qsorder_nlag, self.qsorder_weight)
        x_dde = _extract_dde(sequences)
        x_aaindex = _extract_aaindex_mean(sequences, self.aaindex_table)
        matrix = np.concatenate([x_aac, x_qsorder, x_dde, x_aaindex], axis=1).astype(np.float32)
        if matrix.shape[1] != len(self.aa_feature_names):
            raise ValueError(f"AA feature dimension mismatch: {matrix.shape[1]} != {len(self.aa_feature_names)}")
        return matrix

    def _extract_fp_matrix(self, sequences: list[str]) -> np.ndarray:
        from rdkit import Chem

        generator = self._load_fp_generator()
        vectors = []
        for sequence in sequences:
            mol = Chem.MolFromFASTA(sequence)
            if mol is None:
                raise ValueError(f"RDKit cannot parse peptide sequence {sequence!r}.")
            Chem.SanitizeMol(mol)
            vectors.append(generator.GetCountFingerprintAsNumPy(mol))
        return np.vstack(vectors).astype(np.uint32)

    @torch.no_grad()
    def _extract_esm2_matrix(self, sequences: list[str]) -> np.ndarray:
        self._load_esm2_encoder()
        embeddings = []
        for start in range(0, len(sequences), self.esm2_batch_size):
            batch = sequences[start : start + self.esm2_batch_size]
            encoded = self.esm2_tokenizer(batch, return_tensors="pt", padding=True, add_special_tokens=True)
            input_ids = encoded["input_ids"].to(self.device)
            attention_mask = encoded["attention_mask"].to(self.device)
            outputs = self.esm2_model(input_ids=input_ids, attention_mask=attention_mask)
            hidden = outputs.last_hidden_state
            token_lengths = attention_mask.sum(dim=1).detach().cpu().tolist()
            for row_idx, token_length in enumerate(token_lengths):
                pooled = hidden[row_idx, 1 : int(token_length) - 1].mean(dim=0)
                embeddings.append(pooled.detach().float().cpu().numpy().astype(np.float32))
        return np.vstack(embeddings).astype(np.float32)

    def _predict_aa(self, sequences: list[str]) -> np.ndarray:
        x_aa = self._extract_aa_matrix(sequences)
        frame = _as_feature_frame(x_aa, self.aa_feature_names)
        scores = [np.asarray(model.predict_proba(frame)[:, 1], dtype=np.float64) for model in self.aa_models]
        return np.mean(np.vstack(scores), axis=0)

    def _predict_fp(self, sequences: list[str]) -> np.ndarray:
        x_fp = self._extract_fp_matrix(sequences)
        scores = [np.asarray(model.predict_proba(x_fp)[:, 1], dtype=np.float64) for model in self.fp_models]
        return np.mean(np.vstack(scores), axis=0)

    def _predict_esm2_mlp(self, sequences: list[str]) -> np.ndarray:
        self._load_plm_mlps()
        x_plm = self._extract_esm2_matrix(sequences)
        fold_scores = []
        for scaler, model in zip(self.plm_scalers, self.plm_models):
            x_scaled = scaler.transform(x_plm).astype(np.float32)
            probs = []
            with torch.no_grad():
                for (batch_x,) in _make_tensor_loader(x_scaled, self.plm_batch_size):
                    logits = model(batch_x.to(self.device))
                    probs.append(torch.softmax(logits, dim=1)[:, 1].detach().cpu().numpy())
            fold_scores.append(np.concatenate(probs).astype(np.float64))
        return np.mean(np.vstack(fold_scores), axis=0)

    def _predict_meta(self, esm2_prob: np.ndarray, aa_prob: np.ndarray, fp_prob: np.ndarray) -> np.ndarray:
        meta = np.column_stack([esm2_prob, aa_prob, fp_prob]).astype(np.float64)
        if hasattr(self.meta_model, "predict_proba"):
            try:
                return np.asarray(self.meta_model.predict_proba(meta)[:, 1], dtype=np.float64)
            except AttributeError:
                pass
        decision = np.asarray(self.meta_model.decision_function(meta), dtype=np.float64)
        positive = decision >= 0
        out = np.empty_like(decision)
        out[positive] = 1.0 / (1.0 + np.exp(-decision[positive]))
        exp_values = np.exp(decision[~positive])
        out[~positive] = exp_values / (1.0 + exp_values)
        return out

    def _single_method_results(
        self,
        sequences: list[str],
        threshold: float,
        method: str,
        scores: np.ndarray,
    ) -> list[dict[str, Any]]:
        results = []
        for idx, sequence in enumerate(sequences):
            score = round(float(scores[idx]), 4)
            results.append(
                {
                    "sequence": sequence,
                    "length": len(sequence),
                    "probability": score,
                    "threshold": threshold,
                    "label": "Bitter" if score >= threshold else "Non-bitter",
                    "method": method,
                }
            )
        return results

    def predict(self, sequences: list[str], threshold: float, method: str | None = None) -> list[dict[str, Any]]:
        cleaned = []
        for raw_sequence in sequences:
            sequence = clean_sequence(raw_sequence)
            valid, reason = validate_sequence(sequence)
            if not valid:
                raise ValueError(f"Invalid sequence '{raw_sequence}': {reason}")
            if len(sequence) < self.qsorder_nlag + 1:
                raise ValueError(f"Invalid sequence '{raw_sequence}': bitter descriptors require length >= {self.qsorder_nlag + 1}.")
            cleaned.append(sequence)

        selected_method = _normalise_bitter_method(method)
        if selected_method == "AA_LGBM":
            return self._single_method_results(cleaned, threshold, selected_method, self._predict_aa(cleaned))
        if selected_method == "FP_CatBoost":
            return self._single_method_results(cleaned, threshold, selected_method, self._predict_fp(cleaned))
        if selected_method == "ESM2_t33_MLP":
            return self._single_method_results(cleaned, threshold, selected_method, self._predict_esm2_mlp(cleaned))

        aa_prob = self._predict_aa(cleaned)
        fp_prob = self._predict_fp(cleaned)
        esm2_prob = self._predict_esm2_mlp(cleaned)
        final_prob = self._predict_meta(esm2_prob, aa_prob, fp_prob)

        results = []
        for idx, sequence in enumerate(cleaned):
            score = round(float(final_prob[idx]), 4)
            results.append(
                {
                    "sequence": sequence,
                    "length": len(sequence),
                    "probability": score,
                    "threshold": threshold,
                    "label": "Bitter" if score >= threshold else "Non-bitter",
                    "method": "Bitter_Stacking",
                    "aa_lgbm_probability": round(float(aa_prob[idx]), 4),
                    "fp_catboost_probability": round(float(fp_prob[idx]), 4),
                    "esm2_t33_mlp_probability": round(float(esm2_prob[idx]), 4),
                    "bitter_stacking_probability": score,
                }
            )
        return results


_BITTER_MODEL: BitterFusionStackingModel | None = None
_BITTER_MODEL_LOCK = Lock()


def get_bitter_model() -> BitterFusionStackingModel:
    global _BITTER_MODEL
    if _BITTER_MODEL is None:
        with _BITTER_MODEL_LOCK:
            if _BITTER_MODEL is None:
                _BITTER_MODEL = BitterFusionStackingModel()
    return _BITTER_MODEL
