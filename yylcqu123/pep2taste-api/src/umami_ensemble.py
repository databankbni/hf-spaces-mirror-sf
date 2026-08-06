from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pandas as pd
import torch
from torch.utils.data import DataLoader, TensorDataset

from src.preprocessing import clean_sequence, validate_sequence


APP_DIR = Path(__file__).resolve().parents[1]
MODEL_DEF_DIR = APP_DIR / "model_defs" / "umami"
MODEL_DIR = APP_DIR / "models" / "umami"
CHECKPOINT_DIR = MODEL_DIR / "checkpoints"
ENSEMBLE_DIR = MODEL_DIR / "ensemble"
PRETRAIN_DIR = MODEL_DIR / "pretrained"

BRANCH_NAMES = ["ESM2", "PepBERT", "ProtT5"]
DEFAULT_GRID_WEIGHTS = {"ESM2": 0.4, "PepBERT": 0.2, "ProtT5": 0.4}
BRANCH_METHODS = {
    "ESM2_LoRA": "ESM2",
    "PepBERT_LoRA": "PepBERT",
    "ProtT5_LoRA": "ProtT5",
}
DEFAULT_UMAMI_METHOD = "Umami_LoRA"


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def _path_from_env(name: str, default: Path) -> Path:
    return Path(os.getenv(name, str(default))).expanduser().resolve()


def _pretrained_or_hub(local_path: Path, hub_name: str, required_file: str) -> str:
    return str(local_path) if (local_path / required_file).exists() else hub_name


def _import_module_from_file(module_name: str, file_path: Path):
    if not file_path.exists():
        raise FileNotFoundError(f"Required model-definition script not found: {file_path}")
    if str(MODEL_DEF_DIR) not in sys.path:
        sys.path.insert(0, str(MODEL_DEF_DIR))
    spec = importlib.util.spec_from_file_location(module_name, file_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not import module from {file_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _torch_load(path: Path, map_location: str | torch.device = "cpu") -> Any:
    if not path.exists():
        raise FileNotFoundError(f"Checkpoint not found: {path}")
    try:
        return torch.load(path, map_location=map_location, weights_only=False)
    except TypeError:
        return torch.load(path, map_location=map_location)


def _extract_state_dict(state: Any, branch_name: str) -> dict[str, torch.Tensor]:
    if isinstance(state, dict):
        for key in ["state_dict_trainable", "model_state_dict", "state_dict"]:
            if key in state and isinstance(state[key], dict):
                return state[key]
        if state and all(torch.is_tensor(v) for v in state.values()):
            return state
    keys = list(state.keys())[:20] if isinstance(state, dict) else type(state)
    raise ValueError(f"Could not extract a state_dict for {branch_name}. Checkpoint keys={keys}")


def _make_token_loader(input_ids: torch.Tensor, attention_mask: torch.Tensor, batch_size: int) -> DataLoader:
    dummy_y = torch.zeros(input_ids.shape[0], dtype=torch.long)
    dataset = TensorDataset(input_ids, attention_mask, dummy_y)
    return DataLoader(dataset, batch_size=int(batch_size), shuffle=False)


def _positive_probability(logits: torch.Tensor) -> torch.Tensor:
    if logits.ndim == 1 or logits.shape[-1] == 1:
        return torch.sigmoid(logits.view(-1))
    return torch.softmax(logits, dim=1)[:, 1]


def _weighted_average(probs: dict[str, np.ndarray], weights: dict[str, float]) -> np.ndarray:
    total = float(sum(float(v) for v in weights.values()))
    if total <= 0:
        raise ValueError("Soft-voting weight sum must be positive.")
    score = None
    for name in BRANCH_NAMES:
        value = float(weights.get(name, 0.0)) * np.asarray(probs[name], dtype=np.float64)
        score = value if score is None else score + value
    return score / total


def _normalise_umami_method(method: str | None) -> str:
    if method is None or str(method).strip() == "":
        return DEFAULT_UMAMI_METHOD
    value = str(method).strip()
    key = value.lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "esm2": "ESM2_LoRA",
        "esm2_lora": "ESM2_LoRA",
        "pepbert": "PepBERT_LoRA",
        "pepbert_lora": "PepBERT_LoRA",
        "prott5": "ProtT5_LoRA",
        "prott5_lora": "ProtT5_LoRA",
        "umami": "Umami_LoRA",
        "umami_lora": "Umami_LoRA",
        "umami_lora_ensemble": "Umami_LoRA",
        "softvoting_gridoof_mcc": "Umami_LoRA",
        "softvoting_grid_oof_mcc": "Umami_LoRA",
        "logisticstacking": "Umami_LoRA",
        "logistic_stacking": "Umami_LoRA",
        "auto": "Umami_LoRA",
    }
    if key not in aliases:
        raise ValueError(
            "Unsupported umami method. Use ESM2_LoRA, PepBERT_LoRA, ProtT5_LoRA, or Umami_LoRA."
        )
    return aliases[key]


def _parse_weight_payload(raw: Any) -> dict[str, float] | None:
    if raw is None:
        return None
    if isinstance(raw, dict):
        payload = raw
    else:
        if pd.isna(raw) or str(raw).strip() == "":
            return None
        payload = json.loads(str(raw))
    weights = {name: float(payload[name]) for name in BRANCH_NAMES if name in payload}
    return weights if set(weights) == set(BRANCH_NAMES) else None


def _load_grid_weights(path: Path) -> dict[str, float]:
    if not path.exists():
        return DEFAULT_GRID_WEIGHTS.copy()
    try:
        if path.suffix.lower() == ".json":
            with open(path, "r", encoding="utf-8") as handle:
                cfg = json.load(handle)
            for key in ["selected_weights", "grid_best_weights", "weights"]:
                weights = _parse_weight_payload(cfg.get(key))
                if weights is not None:
                    return weights
            return DEFAULT_GRID_WEIGHTS.copy()

        cfg_df = pd.read_csv(path)
        if cfg_df.empty:
            return DEFAULT_GRID_WEIGHTS.copy()
        for column in ["selected_weights", "grid_best_weights", "Weights"]:
            if column in cfg_df.columns:
                weights = _parse_weight_payload(cfg_df.loc[0, column])
                if weights is not None:
                    return weights
    except Exception:
        return DEFAULT_GRID_WEIGHTS.copy()
    return DEFAULT_GRID_WEIGHTS.copy()


class UmamiThreePLMLoRAEnsemble:
    def __init__(self) -> None:
        self.device = torch.device(
            "cuda" if torch.cuda.is_available() and not _env_bool("UMAMI_FORCE_CPU", False) else "cpu"
        )
        self.fp16 = _env_bool("UMAMI_FP16", True)
        self.final_method = _normalise_umami_method(os.getenv("UMAMI_FINAL_METHOD", DEFAULT_UMAMI_METHOD))

        self.esm_checkpoint = _path_from_env("UMAMI_ESM_CHECKPOINT", CHECKPOINT_DIR / "esm2_final_full_model.pth")
        self.pepbert_checkpoint = _path_from_env("UMAMI_PEPBERT_CHECKPOINT", CHECKPOINT_DIR / "pepbert_final_full_model.pt")
        self.prott5_checkpoint = _path_from_env("UMAMI_PROTT5_CHECKPOINT", CHECKPOINT_DIR / "prott5_final_full_model.pth")
        self.ensemble_config_path = _path_from_env(
            "UMAMI_ENSEMBLE_CONFIG", ENSEMBLE_DIR / "ensemble_plm_config.json"
        )

        self.esm_pretrained_name = os.getenv(
            "UMAMI_ESM_PRETRAINED_NAME",
            _pretrained_or_hub(PRETRAIN_DIR / "esm2_t12_35M_UR50D", "facebook/esm2_t12_35M_UR50D", "config.json"),
        )
        self.pepbert_pretrained_dir = os.getenv(
            "UMAMI_PEPBERT_PRETRAINED_DIR", str(PRETRAIN_DIR / "PepBERT-large-UniParc")
        )
        self.prott5_pretrained_name = os.getenv(
            "UMAMI_PROTT5_PRETRAINED_NAME",
            _pretrained_or_hub(
                PRETRAIN_DIR / "prot_t5_xl_half_uniref50-enc",
                "Rostlab/prot_t5_xl_half_uniref50-enc",
                "config.json",
            ),
        )

        self.esm_mod = _import_module_from_file("hf_esm2_lora_final", MODEL_DEF_DIR / "ESM2_LoRA_Final.py")
        self.pep_mod = _import_module_from_file("hf_pepbert_lora_final", MODEL_DEF_DIR / "PepBERT_LoRA_Final.py")
        self.prott5_mod = _import_module_from_file(
            "hf_prott5_lora_final", MODEL_DEF_DIR / "ProtT5_LoRA_Final.py"
        )

        self.grid_weights = _load_grid_weights(self.ensemble_config_path)

        self.esm_tokenizer = None
        self.esm_model = None
        self.pep_tokenizer = None
        self.pep_model = None
        self.prott5_tokenizer = None
        self.prott5_model = None

    @staticmethod
    def artifacts_status() -> dict[str, str]:
        files = {
            "esm2_checkpoint": CHECKPOINT_DIR / "esm2_final_full_model.pth",
            "pepbert_checkpoint": CHECKPOINT_DIR / "pepbert_final_full_model.pt",
            "prott5_checkpoint": CHECKPOINT_DIR / "prott5_final_full_model.pth",
            "umami_lora_config": ENSEMBLE_DIR / "ensemble_plm_config.json",
            "prott5_definition": MODEL_DEF_DIR / "ProtT5_LoRA_Final.py",
            "pepbert_pretrain": PRETRAIN_DIR / "PepBERT-large-UniParc" / "tokenizer.json",
        }
        return {name: "ok" if path.exists() else f"missing: {path}" for name, path in files.items()}

    def _load_esm2(self) -> None:
        if self.esm_model is not None:
            return
        from transformers import EsmTokenizer

        config = {
            "batch_size": 16,
            "lr": 0.0001,
            "dropout": 0.5,
            "lora_r": 16,
            "lora_alpha": 16,
            "weight_decay": 0.01,
        }
        tokenizer = EsmTokenizer.from_pretrained(self.esm_pretrained_name)
        if tokenizer.pad_token_id is None:
            tokenizer.add_special_tokens({"pad_token": "[PAD]"})
        model = self.esm_mod.setup_model(
            pretrained_name=self.esm_pretrained_name,
            config=config,
            tokenizer=tokenizer,
            lora_dropout=0.10,
        )
        state = _torch_load(self.esm_checkpoint, map_location="cpu")
        model.load_state_dict(_extract_state_dict(state, "ESM2"), strict=False)
        model.to(self.device).eval()
        self.esm_tokenizer = tokenizer
        self.esm_model = model

    def _load_pepbert(self) -> None:
        if self.pep_model is not None:
            return
        cfg = {
            "batch_size": 64,
            "lr": 3e-4,
            "dropout": 0.2,
            "lora_r": 32,
            "lora_alpha": 64,
            "lora_dropout": 0.05,
            "weight_decay": 0.01,
            "pooling_mode": "mean",
            "classifier_hidden_dim": 64,
            "classifier_activation": "gelu",
            "target_modules": ["w_q", "w_v"],
        }
        cfg["trial"] = self.pep_mod.make_trial_name(cfg)
        _, tokenizer, pep_cfg, weights_path = self.pep_mod.load_pepbert_backbone(
            self.pepbert_pretrained_dir,
            device=torch.device("cpu"),
        )
        model = self.pep_mod.build_model(
            pretrained_dir=self.pepbert_pretrained_dir,
            tokenizer=tokenizer,
            pep_cfg=pep_cfg,
            weights_path=weights_path,
            cfg=cfg,
            device=self.device,
        )
        state = _torch_load(self.pepbert_checkpoint, map_location="cpu")
        model.load_state_dict(_extract_state_dict(state, "PepBERT"), strict=False)
        model.float().to(self.device).eval()
        self.pep_tokenizer = tokenizer
        self.pep_model = model

    def _load_prott5(self) -> None:
        if self.prott5_model is not None:
            return
        from transformers import T5Tokenizer

        tokenizer = T5Tokenizer.from_pretrained(self.prott5_pretrained_name, do_lower_case=False)
        if hasattr(self.prott5_mod, "parse_target_modules"):
            target_modules = self.prott5_mod.parse_target_modules("q,v")
        else:
            target_modules = ["q", "v"]
        cfg = {
            "batch_size": 16,
            "eval_batch_size": 32,
            "lr": 1e-4,
            "dropout": 0.3,
            "classifier_hidden_dim": 64,
            "activation": "gelu",
            "lora_r": 4,
            "lora_alpha": 4,
            "lora_dropout": 0.05,
            "target_modules": target_modules,
            "weight_decay": 0.005,
            "grad_accum_steps": 1,
        }
        args = SimpleNamespace(fp16=self.fp16, cpu=self.device.type == "cpu", lora_dropout=cfg["lora_dropout"])
        model = self.prott5_mod.setup_model(
            pretrained_name=self.prott5_pretrained_name,
            config=cfg,
            tokenizer=tokenizer,
            args=args,
            device=self.device,
        )
        state = _torch_load(self.prott5_checkpoint, map_location="cpu")
        model.load_state_dict(_extract_state_dict(state, "ProtT5"), strict=False)
        model.to(self.device).eval()
        self.prott5_tokenizer = tokenizer
        self.prott5_model = model

    def _predict_esm2(self, sequences: np.ndarray) -> np.ndarray:
        self._load_esm2()
        input_ids, attention_mask = self.esm_mod.tokenize_to_tensors(sequences, self.esm_tokenizer, 24)
        loader = _make_token_loader(input_ids, attention_mask, int(os.getenv("UMAMI_ESM_BATCH_SIZE", "32")))
        probs = []
        with torch.no_grad():
            for batch_ids, batch_mask, _ in loader:
                out = self.esm_model(input_ids=batch_ids.to(self.device), attention_mask=batch_mask.to(self.device))
                probs.append(_positive_probability(out["logits"]).detach().cpu().numpy())
        return np.concatenate(probs, axis=0).astype(np.float64)

    def _predict_pepbert(self, sequences: np.ndarray) -> np.ndarray:
        self._load_pepbert()
        input_ids, attention_mask = self.pep_mod.encode_sequences(sequences, self.pep_tokenizer, 24)
        loader = _make_token_loader(input_ids, attention_mask, int(os.getenv("UMAMI_PEPBERT_BATCH_SIZE", "64")))
        probs = []
        with torch.no_grad():
            for batch_ids, batch_mask, _ in loader:
                out = self.pep_model(input_ids=batch_ids.to(self.device), attention_mask=batch_mask.to(self.device))
                probs.append(_positive_probability(out["logits"]).detach().cpu().numpy())
        return np.concatenate(probs, axis=0).astype(np.float64)

    def _predict_prott5(self, sequences: np.ndarray) -> np.ndarray:
        self._load_prott5()
        input_ids, attention_mask = self.prott5_mod.tokenize_to_tensors(sequences, self.prott5_tokenizer, 24)
        loader = _make_token_loader(input_ids, attention_mask, int(os.getenv("UMAMI_PROTT5_BATCH_SIZE", "16")))
        use_amp = bool(self.fp16 and self.device.type == "cuda")
        probs = []
        with torch.no_grad():
            for batch_ids, batch_mask, _ in loader:
                with torch.amp.autocast("cuda", enabled=use_amp):
                    out = self.prott5_model(
                        input_ids=batch_ids.to(self.device),
                        attention_mask=batch_mask.to(self.device),
                    )
                probs.append(_positive_probability(out["logits"]).detach().cpu().numpy())
        return np.concatenate(probs, axis=0).astype(np.float64)

    def predict(self, sequences: list[str], threshold: float, method: str | None = None) -> list[dict[str, Any]]:
        cleaned = []
        for raw_sequence in sequences:
            sequence = clean_sequence(raw_sequence)
            valid, reason = validate_sequence(sequence)
            if not valid:
                raise ValueError(f"Invalid sequence '{raw_sequence}': {reason}")
            cleaned.append(sequence)

        seq_array = np.asarray(cleaned, dtype=object)
        selected_method = _normalise_umami_method(method or self.final_method)

        branch_predictors = {
            "ESM2": self._predict_esm2,
            "PepBERT": self._predict_pepbert,
            "ProtT5": self._predict_prott5,
        }
        if selected_method in BRANCH_METHODS:
            branch_name = BRANCH_METHODS[selected_method]
            scores = branch_predictors[branch_name](seq_array)
            results = []
            for idx, sequence in enumerate(cleaned):
                final_prob = round(float(scores[idx]), 4)
                results.append(
                    {
                        "sequence": sequence,
                        "length": len(sequence),
                        "probability": final_prob,
                        "threshold": threshold,
                        "label": "Umami" if final_prob >= threshold else "Non-umami",
                        "method": selected_method,
                    }
                )
            return results

        probs = {
            "ESM2": self._predict_esm2(seq_array),
            "PepBERT": self._predict_pepbert(seq_array),
            "ProtT5": self._predict_prott5(seq_array),
        }
        final_scores = _weighted_average(probs, self.grid_weights)
        results = []
        for idx, sequence in enumerate(cleaned):
            final_prob = round(float(final_scores[idx]), 4)
            results.append(
                {
                    "sequence": sequence,
                    "length": len(sequence),
                    "probability": final_prob,
                    "threshold": threshold,
                    "label": "Umami" if final_prob >= threshold else "Non-umami",
                    "method": DEFAULT_UMAMI_METHOD,
                    "esm2_probability": round(float(probs["ESM2"][idx]), 4),
                    "pepbert_probability": round(float(probs["PepBERT"][idx]), 4),
                    "prott5_probability": round(float(probs["ProtT5"][idx]), 4),
                    "umami_lora_probability": final_prob,
                }
            )
        return results


_UMAMI_MODEL: UmamiThreePLMLoRAEnsemble | None = None


def get_umami_model() -> UmamiThreePLMLoRAEnsemble:
    global _UMAMI_MODEL
    if _UMAMI_MODEL is None:
        _UMAMI_MODEL = UmamiThreePLMLoRAEnsemble()
    return _UMAMI_MODEL
