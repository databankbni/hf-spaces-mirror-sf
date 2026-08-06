# -*- coding: utf-8 -*-
"""
PepBERT_LoRA_Final.py

Final fixed training/evaluation for the selected PepBERT-LoRA OOF-MCC-best
configuration on binary umami peptide classification.

This script matches the current Umami-Fusion workflow:
  - train_dataset.csv is used for 5-fold cross-validation.
  - test_dataset.csv is used only for independent-test diagnosis.
  - OOF probabilities are saved for downstream ensemble.
  - fixed threshold = 0.5.
  - metrics are computed with utils.metrics.caculate_metric:
    ACC, PRE, SE, SP, F1, AUC, MCC.
  - results are saved under results/lora/pepbert by default.

PepBERT-large is a custom PyTorch Transformer, not a HuggingFace
AutoModelForSequenceClassification checkpoint. Therefore this script loads:
  pretrain/PepBERT-large-UniParc/config.py
  pretrain/PepBERT-large-UniParc/model.py
  pretrain/PepBERT-large-UniParc/tokenizer.json
  pretrain/PepBERT-large-UniParc/tmodel_17.pt

Fixed OOF-AUC-best configuration from pepbert_lora_search_summary.csv:
  trial:            poolmean_r4_a8_lr0.0003_drop0.1_ldrop0.1_bs32_wd0.005_h64_gelu
  pooling:          mean
  batch_size:       32
  learning_rate:    3e-4
  classifier_drop:  0.1
  lora_r:           4
  lora_alpha:       8
  lora_dropout:     0.10
  weight_decay:     0.005
  hidden_dim:       64
  activation:       GELU

Run:
  python PepBERT-LoRA-Best.py

If your folder name/path is different:
  python PepBERT-LoRA-Best.py --pretrained-dir pretrain/PepBERT-large-UniParc
"""

import argparse
import copy
import gc
import importlib.util
import itertools
import os
import random
import re
import sys
import time
import traceback
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from peft import LoraConfig, get_peft_model
from sklearn.model_selection import StratifiedKFold
from tokenizers import Tokenizer
from torch.utils.data import DataLoader, TensorDataset

try:
    from utils.seed import SEED, set_seed
    from utils.metrics import caculate_metric
except ImportError:
    SEED = 42

    def set_seed(seed: int = 42):
        random.seed(seed)
        np.random.seed(seed)
        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
        os.environ["PYTHONHASHSEED"] = str(seed)
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False

    try:
        from metrics import caculate_metric
    except ImportError:
        print("Could not import utils.metrics.caculate_metric. Please run from project root.")
        sys.exit(1)


METRIC_NAMES = ["ACC", "PRE", "SE", "SP", "F1", "AUC", "MCC"]
VALID_POOLING = {"mean", "cls"}
VALID_ACTIVATIONS = {"relu", "gelu", "silu", "leaky_relu"}


def clear_memory():
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


def metric_to_dict(metric) -> Dict[str, float]:
    return {name: float(metric[idx]) for idx, name in enumerate(METRIC_NAMES)}


def metric_from_probs(labels, probs, threshold: float = 0.5):
    labels = np.asarray(labels).astype(int)
    probs = np.asarray(probs, dtype=np.float64)
    preds = (probs >= threshold).astype(int)
    metric, _, _ = caculate_metric(preds, labels, probs)
    return metric


def format_metrics(metric, digits: int = 4) -> str:
    d = metric_to_dict(metric)
    return " | ".join(f"{k}={d[k]:.{digits}f}" for k in METRIC_NAMES)


def normalize_sequence(seq: str) -> str:
    seq = str(seq).upper().strip()
    seq = re.sub(r"\s+", "", seq)
    return seq


def load_dataframe(path: str, seq_col: str, label_col: str):
    if not os.path.exists(path):
        raise FileNotFoundError(f"Data file not found: {path}")

    df = pd.read_csv(path)
    if seq_col not in df.columns:
        raise ValueError(f"Sequence column '{seq_col}' not found in {path}")
    if label_col not in df.columns:
        raise ValueError(f"Label column '{label_col}' not found in {path}")

    df = df[[seq_col, label_col]].dropna().reset_index(drop=True)
    df[seq_col] = df[seq_col].astype(str).map(normalize_sequence)
    df = df[df[seq_col].str.len() > 0].reset_index(drop=True)
    df[label_col] = df[label_col].astype(int)
    return df, df[seq_col].values, df[label_col].values


def report_sequence_quality(train_seqs, test_seqs, max_length: int):
    train_norm = np.asarray([normalize_sequence(x) for x in train_seqs], dtype=object)
    test_norm = np.asarray([normalize_sequence(x) for x in test_seqs], dtype=object)

    train_unique = set(train_norm)
    test_unique = set(test_norm)
    overlap = train_unique & test_unique
    max_train_len = max(len(x) for x in train_norm)
    max_test_len = max(len(x) for x in test_norm)
    max_seq_len = max(max_train_len, max_test_len)

    print(f"Train duplicated sequences: {len(train_norm) - len(train_unique)}")
    print(f"Test duplicated sequences:  {len(test_norm) - len(test_unique)}")
    print(f"Train/Test overlap:         {len(overlap)}")
    print(f"Max train sequence length:  {max_train_len}")
    print(f"Max test sequence length:   {max_test_len}")

    if overlap:
        print("WARNING: train/test sequence overlap detected. First examples:")
        print(list(overlap)[:10])

    if max_seq_len + 2 > max_length:
        print(
            f"WARNING: max_length={max_length} may truncate sequences. "
            f"Maximum peptide length + [SOS]/[EOS] = {max_seq_len + 2}."
        )


def import_module_from_file(module_name: str, file_path: str):
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Required PepBERT file not found: {file_path}")

    spec = importlib.util.spec_from_file_location(module_name, file_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not import module from {file_path}")

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def torch_load_compat(path: str, map_location):
    try:
        return torch.load(path, map_location=map_location, weights_only=False)
    except TypeError:
        return torch.load(path, map_location=map_location)


def load_pepbert_backbone(pretrained_dir: str, device: torch.device):
    model_py = os.path.join(pretrained_dir, "model.py")
    config_py = os.path.join(pretrained_dir, "config.py")
    tokenizer_json = os.path.join(pretrained_dir, "tokenizer.json")

    if not os.path.exists(tokenizer_json):
        raise FileNotFoundError(f"tokenizer.json not found: {tokenizer_json}")

    model_module = import_module_from_file("pepbert_model_module", model_py)
    config_module = import_module_from_file("pepbert_config_module", config_py)

    if not hasattr(model_module, "build_transformer"):
        raise AttributeError("model.py must define build_transformer(...).")
    if not hasattr(config_module, "get_config"):
        raise AttributeError("config.py must define get_config().")

    tokenizer = Tokenizer.from_file(tokenizer_json)
    pep_cfg = config_module.get_config()

    src_seq_len = int(pep_cfg.get("seq_len", 52))
    d_model = int(pep_cfg.get("d_model", 320))

    backbone = model_module.build_transformer(
        src_vocab_size=tokenizer.get_vocab_size(),
        src_seq_len=src_seq_len,
        d_model=d_model,
    )

    weights_path = os.path.join(pretrained_dir, "tmodel_17.pt")
    if not os.path.exists(weights_path):
        # Fallback: pick the latest tmodel_*.pt in the directory.
        candidates = sorted(
            [os.path.join(pretrained_dir, f) for f in os.listdir(pretrained_dir) if f.startswith("tmodel_") and f.endswith(".pt")]
        )
        if not candidates:
            raise FileNotFoundError(f"No tmodel_*.pt found in {pretrained_dir}")
        weights_path = candidates[-1]

    state = torch_load_compat(weights_path, map_location=device)
    state_dict = state["model_state_dict"] if isinstance(state, dict) and "model_state_dict" in state else state

    try:
        backbone.load_state_dict(state_dict, strict=True)
    except RuntimeError as e:
        print("WARNING: strict=True load_state_dict failed. Retrying strict=False.")
        print(str(e)[:1000])
        missing, unexpected = backbone.load_state_dict(state_dict, strict=False)
        print(f"Missing keys: {len(missing)} | Unexpected keys: {len(unexpected)}")

    return backbone, tokenizer, pep_cfg, weights_path


def token_id(tokenizer: Tokenizer, token: str) -> Optional[int]:
    try:
        idx = tokenizer.token_to_id(token)
        return None if idx is None else int(idx)
    except Exception:
        return None


def encode_sequences(sequences, tokenizer: Tokenizer, max_length: int):
    pad_id = token_id(tokenizer, "[PAD]")
    sos_id = token_id(tokenizer, "[SOS]")
    eos_id = token_id(tokenizer, "[EOS]")

    if pad_id is None:
        pad_id = 0
    if sos_id is None or eos_id is None:
        raise ValueError("PepBERT tokenizer must contain [SOS] and [EOS] tokens.")

    all_ids = []
    all_masks = []

    for seq in sequences:
        seq = normalize_sequence(seq)
        ids = tokenizer.encode(seq).ids
        ids = ids[: max(0, int(max_length) - 2)]
        ids = [sos_id] + ids + [eos_id]
        attention = [1] * len(ids)

        if len(ids) < max_length:
            pad_len = max_length - len(ids)
            ids = ids + [pad_id] * pad_len
            attention = attention + [0] * pad_len
        else:
            ids = ids[:max_length]
            attention = attention[:max_length]

        all_ids.append(ids)
        all_masks.append(attention)

    return (
        torch.tensor(all_ids, dtype=torch.long),
        torch.tensor(all_masks, dtype=torch.long),
    )


def build_activation(name: str):
    name = str(name).lower()
    if name == "relu":
        return nn.ReLU()
    if name == "gelu":
        return nn.GELU()
    if name == "silu":
        return nn.SiLU()
    if name == "leaky_relu":
        return nn.LeakyReLU(negative_slope=0.01)
    raise ValueError(f"Unsupported activation: {name}")


class PepBERTClassificationHead(nn.Module):
    def __init__(self, input_dim: int, hidden_dim: int, dropout: float, activation: str):
        super().__init__()
        self.layers = nn.Sequential(
            nn.Dropout(float(dropout)),
            nn.Linear(int(input_dim), int(hidden_dim)),
            build_activation(activation),
            nn.Linear(int(hidden_dim), 2),
        )
        for layer in self.layers:
            if isinstance(layer, nn.Linear):
                nn.init.xavier_uniform_(layer.weight)
                if layer.bias is not None:
                    nn.init.zeros_(layer.bias)

    def forward(self, x):
        return self.layers(x)


class PepBERTForBinaryClassification(nn.Module):
    def __init__(
        self,
        backbone: nn.Module,
        d_model: int,
        tokenizer: Tokenizer,
        pooling_mode: str = "mean",
        classifier_hidden_dim: int = 64,
        classifier_dropout: float = 0.2,
        classifier_activation: str = "gelu",
    ):
        super().__init__()
        pooling_mode = str(pooling_mode).lower()
        if pooling_mode not in VALID_POOLING:
            raise ValueError(f"Unsupported pooling_mode={pooling_mode}.")

        self.backbone = backbone
        self.pooling_mode = pooling_mode
        self.num_labels = 2

        self.pad_id = token_id(tokenizer, "[PAD]")
        self.sos_id = token_id(tokenizer, "[SOS]")
        self.eos_id = token_id(tokenizer, "[EOS]")

        self.classifier = PepBERTClassificationHead(
            input_dim=d_model,
            hidden_dim=classifier_hidden_dim,
            dropout=classifier_dropout,
            activation=classifier_activation,
        )

    def encoder_mask(self, attention_mask):
        return attention_mask[:, None, None, :].to(dtype=torch.long)

    def residue_mask(self, input_ids, attention_mask):
        mask = attention_mask.bool()
        for sid in [self.pad_id, self.sos_id, self.eos_id]:
            if sid is not None:
                mask = mask & (input_ids != int(sid))
        zero_rows = mask.sum(dim=1) == 0
        if zero_rows.any():
            mask[zero_rows] = attention_mask.bool()[zero_rows]
        return mask

    def pool_hidden(self, hidden, input_ids, attention_mask):
        if self.pooling_mode == "cls":
            # Position 0 is [SOS], used as a CLS-like global token.
            return hidden[:, 0, :]

        mask = self.residue_mask(input_ids, attention_mask)
        mask_f = mask.unsqueeze(-1).float()
        summed = (hidden * mask_f).sum(dim=1)
        denom = torch.clamp(mask_f.sum(dim=1), min=1e-9)
        return summed / denom

    def forward(self, input_ids=None, attention_mask=None, labels=None, **kwargs):
        hidden = self.backbone.encode(input_ids, self.encoder_mask(attention_mask))
        pooled = self.pool_hidden(hidden, input_ids, attention_mask)
        logits = self.classifier(pooled)

        loss = None
        if labels is not None:
            loss = nn.CrossEntropyLoss()(logits.view(-1, self.num_labels), labels.view(-1))

        return {"loss": loss, "logits": logits}


def count_trainable_parameters(model):
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    total = sum(p.numel() for p in model.parameters())
    return trainable, total


def build_model(pretrained_dir: str, tokenizer: Tokenizer, pep_cfg: Dict, weights_path: str, cfg: Dict, device: torch.device):
    # Rebuild and reload the backbone for every fold/trial to avoid weight leakage.
    backbone, _, _, _ = load_pepbert_backbone(pretrained_dir, device=torch.device("cpu"))
    d_model = int(pep_cfg.get("d_model", 320))

    model = PepBERTForBinaryClassification(
        backbone=backbone,
        d_model=d_model,
        tokenizer=tokenizer,
        pooling_mode=cfg["pooling_mode"],
        classifier_hidden_dim=cfg["classifier_hidden_dim"],
        classifier_dropout=cfg["dropout"],
        classifier_activation=cfg["classifier_activation"],
    )

    # Freeze the pretrained PepBERT backbone before LoRA injection.
    for p in model.backbone.parameters():
        p.requires_grad = False

    lora_config = LoraConfig(
        inference_mode=False,
        r=int(cfg["lora_r"]),
        lora_alpha=int(cfg["lora_alpha"]),
        lora_dropout=float(cfg["lora_dropout"]),
        target_modules=list(cfg["target_modules"]),
        bias="none",
        modules_to_save=["classifier"],
    )

    model = get_peft_model(model, lora_config)
    trainable, total = count_trainable_parameters(model)
    print(f"Trainable parameters: {trainable:,} / {total:,} ({100.0 * trainable / max(1, total):.4f}%)")
    return model


def clone_state_dict_cpu(model):
    return {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}


def load_state_dict_to_model(model, state):
    model.load_state_dict(state, strict=True)


def make_loader(input_ids, attention_mask, labels, indices, batch_size: int, shuffle: bool = False):
    indices = np.asarray(indices)
    y = torch.tensor(labels[indices], dtype=torch.long)
    ds = TensorDataset(input_ids[indices], attention_mask[indices], y)
    return DataLoader(ds, batch_size=int(batch_size), shuffle=shuffle)


def train_one_epoch(model, loader, optimizer, scaler, device, use_amp: bool, grad_clip: float):
    model.train()
    total_loss = 0.0
    total_n = 0

    for input_ids, attention_mask, labels in loader:
        input_ids = input_ids.to(device)
        attention_mask = attention_mask.to(device)
        labels = labels.to(device)

        optimizer.zero_grad(set_to_none=True)
        with torch.amp.autocast("cuda", enabled=use_amp):
            out = model(input_ids=input_ids, attention_mask=attention_mask, labels=labels)
            loss = out["loss"]

        scaler.scale(loss).backward()
        scaler.unscale_(optimizer)

        if grad_clip > 0:
            nn.utils.clip_grad_norm_(model.parameters(), float(grad_clip))

        scaler.step(optimizer)
        scaler.update()

        bs = int(labels.size(0))
        total_loss += float(loss.detach().item()) * bs
        total_n += bs

    return total_loss / max(1, total_n)


def evaluate_loader(model, loader, device, threshold: float):
    model.eval()
    probs_all = []
    labels_all = []
    total_loss = 0.0
    total_n = 0

    with torch.no_grad():
        for input_ids, attention_mask, labels in loader:
            input_ids = input_ids.to(device)
            attention_mask = attention_mask.to(device)
            labels = labels.to(device)

            out = model(input_ids=input_ids, attention_mask=attention_mask, labels=labels)
            logits = out["logits"]
            loss = out["loss"]
            probs = torch.softmax(logits, dim=1)[:, 1]

            bs = int(labels.size(0))
            total_loss += float(loss.item()) * bs
            total_n += bs
            probs_all.append(probs.detach().cpu().numpy())
            labels_all.append(labels.detach().cpu().numpy())

    probs_all = np.concatenate(probs_all, axis=0)
    labels_all = np.concatenate(labels_all, axis=0)
    metric = metric_from_probs(labels_all, probs_all, threshold=threshold)
    return probs_all, total_loss / max(1, total_n), metric


def train_one_fold(cfg, fold, train_ids, train_mask, y_train, tr_idx, va_idx, tokenizer, pep_cfg, weights_path, args, device, checkpoint_dir=None):
    train_loader = make_loader(train_ids, train_mask, y_train, tr_idx, cfg["batch_size"], shuffle=True)
    valid_loader = make_loader(train_ids, train_mask, y_train, va_idx, cfg["batch_size"] * 2, shuffle=False)

    model = build_model(args.pretrained_dir, tokenizer, pep_cfg, weights_path, cfg, device).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=float(cfg["lr"]), weight_decay=float(cfg["weight_decay"]))

    use_amp = bool(args.fp16 and torch.cuda.is_available() and not args.cpu)
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp)

    best_valid_loss = float("inf")
    best_epoch = 0
    best_train_loss = None
    best_state = None
    wait = 0
    history_rows = []

    for epoch in range(1, args.max_epochs + 1):
        train_loss = train_one_epoch(model, train_loader, optimizer, scaler, device, use_amp, args.grad_clip)
        valid_probs, valid_loss, valid_metric = evaluate_loader(model, valid_loader, device, args.threshold)

        history_rows.append(
            {
                "Trial": cfg["trial"],
                "Fold": fold,
                "Epoch": epoch,
                "Train_Loss": train_loss,
                "Valid_Loss": valid_loss,
                "Valid_ACC": valid_metric[0],
                "Valid_PRE": valid_metric[1],
                "Valid_SE": valid_metric[2],
                "Valid_SP": valid_metric[3],
                "Valid_F1": valid_metric[4],
                "Valid_AUC": valid_metric[5],
                "Valid_MCC": valid_metric[6],
            }
        )

        if args.print_epoch:
            print(
                f"{cfg['trial']} | Fold {fold:02d} | Epoch {epoch:03d} | "
                f"train_loss={train_loss:.5f} | valid_loss={valid_loss:.5f} | "
                f"valid_auc={valid_metric[5]:.5f} | valid_mcc={valid_metric[6]:.5f} | valid_se={valid_metric[2]:.5f}"
            )

        if valid_loss < best_valid_loss - args.min_delta:
            best_valid_loss = valid_loss
            best_epoch = epoch
            best_train_loss = train_loss
            best_state = clone_state_dict_cpu(model)
            wait = 0
        else:
            wait += 1

        if wait >= args.patience:
            if args.print_epoch:
                print(f"{cfg['trial']} | Fold {fold:02d} early stopped at epoch {epoch}.")
            break

    if best_state is None:
        raise RuntimeError(f"{cfg['trial']} fold {fold}: no best state captured.")

    load_state_dict_to_model(model, best_state)
    valid_probs, valid_loss, valid_metric = evaluate_loader(model, valid_loader, device, args.threshold)

    print(
        f"{cfg['trial']} | Fold {fold} best | epoch={best_epoch} | "
        f"valid_loss={valid_loss:.5f} | {format_metrics(valid_metric)}"
    )

    fold_weight_path = None
    if checkpoint_dir is not None:
        os.makedirs(checkpoint_dir, exist_ok=True)
        fold_weight_path = os.path.join(checkpoint_dir, f"fold{fold}_best.pt")
        torch.save(
            {
                "model_state_dict": best_state,
                "trial_config": cfg,
                "pepbert_config": pep_cfg,
                "weights_path": weights_path,
                "fold": fold,
                "best_epoch": best_epoch,
                "best_valid_loss": valid_loss,
            },
            fold_weight_path,
        )

    del model
    clear_memory()

    return {
        "valid_probs": valid_probs,
        "best_epoch": best_epoch,
        "best_train_loss": best_train_loss,
        "best_valid_loss": valid_loss,
        "valid_metric": valid_metric,
        "history_rows": history_rows,
        "fold_weight_path": fold_weight_path,
    }


def train_full_and_predict_test(cfg, final_epochs, train_ids, train_mask, y_train, test_ids, test_mask, y_test, tokenizer, pep_cfg, weights_path, args, device, trial_checkpoint_dir=None):
    train_idx = np.arange(len(y_train))
    test_idx = np.arange(len(y_test))

    train_loader = make_loader(train_ids, train_mask, y_train, train_idx, cfg["batch_size"], shuffle=True)
    test_loader = make_loader(test_ids, test_mask, y_test, test_idx, cfg["batch_size"] * 2, shuffle=False)

    model = build_model(args.pretrained_dir, tokenizer, pep_cfg, weights_path, cfg, device).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=float(cfg["lr"]), weight_decay=float(cfg["weight_decay"]))

    use_amp = bool(args.fp16 and torch.cuda.is_available() and not args.cpu)
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp)

    final_history_rows = []
    for epoch in range(1, int(final_epochs) + 1):
        train_loss = train_one_epoch(model, train_loader, optimizer, scaler, device, use_amp, args.grad_clip)
        final_history_rows.append({"Trial": cfg["trial"], "Epoch": epoch, "Train_Loss": train_loss})
        if args.print_final_epoch:
            print(f"{cfg['trial']} | Final retrain | Epoch {epoch:03d}/{final_epochs:03d} | train_loss={train_loss:.5f}")

    final_model_path = None
    if trial_checkpoint_dir is not None:
        os.makedirs(trial_checkpoint_dir, exist_ok=True)
        final_model_path = os.path.join(trial_checkpoint_dir, "final_full_model.pt")
        torch.save(
            {
                "model_state_dict": model.state_dict(),
                "trial_config": cfg,
                "pepbert_config": pep_cfg,
                "weights_path": weights_path,
            },
            final_model_path,
        )

    test_probs, test_loss, test_metric = evaluate_loader(model, test_loader, device, args.threshold)

    del model
    clear_memory()

    return {
        "test_probs": test_probs,
        "test_loss": test_loss,
        "test_metric": test_metric,
        "final_history_rows": final_history_rows,
        "final_model_path": final_model_path,
    }


def make_trial_name(cfg: Dict) -> str:
    return (
        f"pool{cfg['pooling_mode']}"
        f"_r{cfg['lora_r']}_a{cfg['lora_alpha']}"
        f"_lr{cfg['lr']}"
        f"_drop{cfg['dropout']}"
        f"_ldrop{cfg['lora_dropout']}"
        f"_bs{cfg['batch_size']}"
        f"_wd{cfg['weight_decay']}"
        f"_h{cfg['classifier_hidden_dim']}"
        f"_{cfg['classifier_activation']}"
    )


def generate_configs(args) -> List[Dict]:
    configs = []
    for batch_size, lr, dropout, lora_r, lora_dropout, weight_decay, pooling_mode, hidden_dim, activation in itertools.product(
        args.batch_sizes,
        args.learning_rates,
        args.dropouts,
        args.lora_rs,
        args.lora_dropouts,
        args.weight_decays,
        args.pooling_modes,
        args.classifier_hidden_dims,
        args.classifier_activations,
    ):
        cfg = {
            "batch_size": int(batch_size),
            "lr": float(lr),
            "dropout": float(dropout),
            "lora_r": int(lora_r),
            "lora_alpha": int(lora_r) * int(args.lora_alpha_multiplier),
            "lora_dropout": float(lora_dropout),
            "weight_decay": float(weight_decay),
            "pooling_mode": str(pooling_mode).lower(),
            "classifier_hidden_dim": int(hidden_dim),
            "classifier_activation": str(activation).lower(),
            "target_modules": list(args.target_modules),
        }
        cfg["trial"] = make_trial_name(cfg)
        configs.append(cfg)
    return configs


def load_finished_trials(summary_path: str) -> Tuple[pd.DataFrame, set]:
    if not os.path.exists(summary_path):
        return pd.DataFrame(), set()
    df = pd.read_csv(summary_path)
    if "Trial" not in df.columns:
        return df, set()
    if "Status" in df.columns:
        finished = set(df.loc[df["Status"].fillna("OK") != "FAILED", "Trial"].astype(str))
    else:
        finished = set(df["Trial"].astype(str))
    return df, finished


def save_summary(rows: List[Dict], summary_path: str):
    os.makedirs(os.path.dirname(summary_path), exist_ok=True)
    pd.DataFrame(rows).to_csv(summary_path, index=False)


def build_result_row(cfg, status, cv_mean=None, cv_std=None, oof_metric=None, test_metric=None, best_epochs=None, mean_best_epoch=None, elapsed_seconds=None, error_message=None):
    row = {
        "Trial": cfg["trial"],
        "Status": status,
        "Pooling": cfg["pooling_mode"],
        "Batch_Size": cfg["batch_size"],
        "Learning_Rate": cfg["lr"],
        "Dropout": cfg["dropout"],
        "LoRA_R": cfg["lora_r"],
        "LoRA_Alpha": cfg["lora_alpha"],
        "LoRA_Dropout": cfg["lora_dropout"],
        "Weight_Decay": cfg["weight_decay"],
        "Classifier_Hidden_Dim": cfg["classifier_hidden_dim"],
        "Classifier_Activation": cfg["classifier_activation"],
        "Target_Modules": ",".join(cfg["target_modules"]),
        "Best_Epochs": str(best_epochs) if best_epochs is not None else "",
        "Mean_Best_Epoch": mean_best_epoch,
        "Elapsed_Seconds": elapsed_seconds,
        "Error": error_message,
    }
    for prefix, metric in [("CV", cv_mean), ("CV_STD", cv_std), ("OOF", oof_metric), ("Test", test_metric)]:
        if metric is None:
            continue
        md = metric_to_dict(metric)
        for k, v in md.items():
            if prefix == "CV":
                row[f"CV_{k}_mean"] = v
            elif prefix == "CV_STD":
                row[f"CV_{k}_std"] = v
            else:
                row[f"{prefix}_{k}"] = v
    return row


def print_top_trials(df_results: pd.DataFrame):
    if df_results.empty:
        print("No result rows available.")
        return
    if "Status" in df_results.columns:
        valid_df = df_results[df_results["Status"].fillna("OK") != "FAILED"].copy()
    else:
        valid_df = df_results.copy()
    if valid_df.empty:
        print("No valid trials available.")
        return

    sort_cols = [c for c in ["CV_AUC_mean", "OOF_AUC", "CV_MCC_mean", "OOF_MCC"] if c in valid_df.columns]
    if not sort_cols:
        print("No metric columns available for sorting.")
        return

    top = valid_df.sort_values(sort_cols, ascending=[False] * len(sort_cols)).head(10)
    display_cols = [
        "Trial", "Pooling", "Batch_Size", "Learning_Rate", "Dropout", "LoRA_R",
        "LoRA_Dropout", "Weight_Decay", "CV_ACC_mean", "CV_SE_mean",
        "CV_AUC_mean", "CV_MCC_mean", "OOF_ACC", "OOF_SE", "OOF_AUC",
        "OOF_MCC", "Test_ACC", "Test_SE", "Test_AUC", "Test_MCC",
    ]
    display_cols = [c for c in display_cols if c in top.columns]
    print("\nTop trials by CV_AUC_mean -> OOF_AUC -> CV_MCC_mean -> OOF_MCC")
    print("-" * 100)
    print(top[display_cols].to_string(index=False, float_format=lambda x: f"{x:.6f}"))




def print_metric_table(title: str, rows: List[Dict]):
    print("\n" + title)
    print("-" * len(title))
    df = pd.DataFrame(rows)
    display_cols = ["Model", "Split", "ACC", "PRE", "SE", "SP", "F1", "AUC", "MCC"]
    print(df[display_cols].to_string(index=False, float_format=lambda x: f"{x:.6f}"))


def build_summary_row(model_name: str, split: str, metric, extra: Optional[Dict] = None):
    row = {"Model": model_name, "Split": split}
    row.update(metric_to_dict(metric))
    if extra:
        row.update(extra)
    return row


def run_final(args):
    set_seed(SEED)

    metrics_dir = os.path.join(args.output_dir, "metrics")
    prediction_dir = os.path.join(args.output_dir, "predictions")
    history_dir = os.path.join(args.output_dir, "histories")
    config_dir = os.path.join(args.output_dir, "configs")
    checkpoint_dir = os.path.join(args.output_dir, "checkpoints")
    for d in [metrics_dir, prediction_dir, history_dir, config_dir, checkpoint_dir]:
        os.makedirs(d, exist_ok=True)

    device = torch.device("cuda" if torch.cuda.is_available() and not args.cpu else "cpu")

    cfg = {
        "batch_size": int(args.batch_size),
        "lr": float(args.lr),
        "dropout": float(args.dropout),
        "lora_r": int(args.lora_r),
        "lora_alpha": int(args.lora_alpha),
        "lora_dropout": float(args.lora_dropout),
        "weight_decay": float(args.weight_decay),
        "pooling_mode": str(args.pooling_mode).lower(),
        "classifier_hidden_dim": int(args.classifier_hidden_dim),
        "classifier_activation": str(args.classifier_activation).lower(),
        "target_modules": list(args.target_modules),
    }
    cfg["trial"] = make_trial_name(cfg)

    print("=" * 100)
    print("PepBERT LoRA final fixed training")
    print(f"Device: {device}")
    print(f"PepBERT directory: {args.pretrained_dir}")
    print(f"Output directory: {args.output_dir}")
    print(f"Final trial: {cfg['trial']}")
    print(f"Early stopping monitor: validation loss | patience={args.patience}")
    print(f"Metrics: {', '.join(METRIC_NAMES)}")
    print("=" * 100)

    df_train, train_seqs, y_train = load_dataframe(args.train_csv, args.seq_col, args.label_col)
    df_test, test_seqs, y_test = load_dataframe(args.test_csv, args.seq_col, args.label_col)
    report_sequence_quality(train_seqs, test_seqs, args.max_length)

    print("\nLoading PepBERT backbone/tokenizer once for metadata check...")
    _, tokenizer, pep_cfg, weights_path = load_pepbert_backbone(args.pretrained_dir, device=torch.device("cpu"))
    print(f"PepBERT config: seq_len={pep_cfg.get('seq_len')} | d_model={pep_cfg.get('d_model')}")
    print(f"PepBERT weights: {weights_path}")
    print(f"Tokenizer vocab size: {tokenizer.get_vocab_size()}")

    pep_seq_len = int(pep_cfg.get("seq_len", 52))
    if args.max_length > pep_seq_len:
        raise ValueError(f"max_length={args.max_length} exceeds PepBERT positional seq_len={pep_seq_len}.")

    print(f"\nEncoding with max_length={args.max_length}")
    train_ids, train_mask = encode_sequences(train_seqs, tokenizer, args.max_length)
    test_ids, test_mask = encode_sequences(test_seqs, tokenizer, args.max_length)

    print(f"Train samples: {len(y_train)}")
    print(f"Test samples:  {len(y_test)}")
    print("=" * 100)

    skf = StratifiedKFold(n_splits=args.n_splits, shuffle=True, random_state=SEED)

    oof_probs = np.zeros(len(y_train), dtype=np.float64)
    oof_folds = np.zeros(len(y_train), dtype=np.int64)
    fold_metrics = []
    fold_rows = []
    all_history_rows = []
    best_epochs = []

    start_time = time.time()

    for fold, (tr_idx, va_idx) in enumerate(skf.split(train_seqs, y_train), 1):
        set_seed(SEED + fold)

        print("\n" + "=" * 100)
        print(f"Training fold {fold}/{args.n_splits}")
        print("=" * 100)

        fold_result = train_one_fold(
            cfg=cfg,
            fold=fold,
            train_ids=train_ids,
            train_mask=train_mask,
            y_train=y_train,
            tr_idx=tr_idx,
            va_idx=va_idx,
            tokenizer=tokenizer,
            pep_cfg=pep_cfg,
            weights_path=weights_path,
            args=args,
            device=device,
            checkpoint_dir=checkpoint_dir,
        )

        oof_probs[va_idx] = fold_result["valid_probs"]
        oof_folds[va_idx] = fold
        fold_metrics.append(fold_result["valid_metric"])
        best_epochs.append(int(fold_result["best_epoch"]))
        all_history_rows.extend(fold_result["history_rows"])

        row = {
            "Trial": cfg["trial"],
            "Fold": fold,
            "Best_Epoch": fold_result["best_epoch"],
            "Best_Train_Loss": fold_result["best_train_loss"],
            "Best_Valid_Loss": fold_result["best_valid_loss"],
            "Fold_Weight_Path": fold_result["fold_weight_path"],
        }
        row.update({f"Valid_{k}": v for k, v in metric_to_dict(fold_result["valid_metric"]).items()})
        fold_rows.append(row)

    fold_metrics_arr = np.asarray(fold_metrics, dtype=np.float64)
    cv_mean = fold_metrics_arr.mean(axis=0)
    cv_std = fold_metrics_arr.std(axis=0)
    oof_metric = metric_from_probs(y_train, oof_probs, threshold=args.threshold)
    mean_best_epoch = max(1, int(round(float(np.mean(best_epochs)))))

    print("\n" + "=" * 100)
    print("5-fold CV finished.")
    print(f"Best epochs per fold: {best_epochs}")
    print(f"Mean best epoch for full retraining: {mean_best_epoch}")
    print(f"OOF: {format_metrics(oof_metric)}")
    print("=" * 100)

    set_seed(SEED)
    print("\n" + "=" * 100)
    print(f"Full retraining on all training data for {mean_best_epoch} epochs")
    print("=" * 100)

    full_result = train_full_and_predict_test(
        cfg=cfg,
        final_epochs=mean_best_epoch,
        train_ids=train_ids,
        train_mask=train_mask,
        y_train=y_train,
        test_ids=test_ids,
        test_mask=test_mask,
        y_test=y_test,
        tokenizer=tokenizer,
        pep_cfg=pep_cfg,
        weights_path=weights_path,
        args=args,
        device=device,
        trial_checkpoint_dir=checkpoint_dir,
    )

    test_probs = full_result["test_probs"]
    test_loss = full_result["test_loss"]
    test_metric = full_result["test_metric"]
    final_history_rows = full_result["final_history_rows"]
    final_model_path = full_result["final_model_path"]
    elapsed = time.time() - start_time

    fold_summary_path = os.path.join(metrics_dir, "pepbert_lora_final_fold_summary.csv")
    summary_path = os.path.join(metrics_dir, "pepbert_lora_final_summary.csv")
    fold_history_path = os.path.join(history_dir, "pepbert_lora_final_fold_history.csv")
    final_history_path = os.path.join(history_dir, "pepbert_lora_final_full_retrain_history.csv")
    oof_path = os.path.join(prediction_dir, "pepbert_lora_final_oof_predictions.csv")
    test_path = os.path.join(prediction_dir, "pepbert_lora_final_test_predictions.csv")
    config_path = os.path.join(config_dir, "pepbert_lora_final_config.csv")

    pd.DataFrame(fold_rows).to_csv(fold_summary_path, index=False)
    pd.DataFrame(all_history_rows).to_csv(fold_history_path, index=False)
    pd.DataFrame(final_history_rows).to_csv(final_history_path, index=False)

    oof_df = df_train.copy()
    oof_df["Model"] = "PepBERT_LoRA_Final"
    oof_df["Trial"] = cfg["trial"]
    oof_df["Fold"] = oof_folds
    oof_df["PepBERT_LoRA_OOF_Prob"] = oof_probs
    oof_df.to_csv(oof_path, index=False)

    test_df = df_test.copy()
    test_df["Model"] = "PepBERT_LoRA_Final"
    test_df["Trial"] = cfg["trial"]
    test_df["PepBERT_LoRA_Test_Prob"] = test_probs
    test_df.to_csv(test_path, index=False)

    summary_rows = []
    cv_row = {"Model": "PepBERT_LoRA_Final", "Split": "5Fold_CV_Mean"}
    cv_row.update(metric_to_dict(cv_mean))
    summary_rows.append(cv_row)

    cv_std_row = {"Model": "PepBERT_LoRA_Final", "Split": "5Fold_CV_Std"}
    cv_std_row.update(metric_to_dict(cv_std))
    summary_rows.append(cv_std_row)

    summary_rows.append(build_summary_row("PepBERT_LoRA_Final", "OOF", oof_metric))
    summary_rows.append(
        build_summary_row(
            "PepBERT_LoRA_Final",
            "Independent_Test",
            test_metric,
            extra={"Test_Loss": test_loss},
        )
    )
    pd.DataFrame(summary_rows).to_csv(summary_path, index=False)

    config_row = {
        "pretrained_dir": args.pretrained_dir,
        "weights_path": weights_path,
        "trial": cfg["trial"],
        "batch_size": cfg["batch_size"],
        "lr": cfg["lr"],
        "dropout": cfg["dropout"],
        "lora_r": cfg["lora_r"],
        "lora_alpha": cfg["lora_alpha"],
        "lora_dropout": cfg["lora_dropout"],
        "weight_decay": cfg["weight_decay"],
        "pooling_mode": cfg["pooling_mode"],
        "classifier_hidden_dim": cfg["classifier_hidden_dim"],
        "classifier_activation": cfg["classifier_activation"],
        "target_modules": ",".join(cfg["target_modules"]),
        "max_length": args.max_length,
        "n_splits": args.n_splits,
        "max_epochs": args.max_epochs,
        "patience": args.patience,
        "min_delta": args.min_delta,
        "threshold": args.threshold,
        "fp16": args.fp16,
        "best_epochs": str(best_epochs),
        "mean_best_epoch": mean_best_epoch,
        "test_loss": test_loss,
        "final_model_path": final_model_path,
        "elapsed_seconds": round(elapsed, 1),
    }
    pd.DataFrame([config_row]).to_csv(config_path, index=False)

    print("\n" + "=" * 100)
    print("Final results")
    print("=" * 100)
    print_metric_table("5-fold CV mean / std, OOF, and independent test", summary_rows)

    print("\nSaved files:")
    print(f"  Summary:              {summary_path}")
    print(f"  Fold summary:         {fold_summary_path}")
    print(f"  Fold train history:   {fold_history_path}")
    print(f"  Final train history:  {final_history_path}")
    print(f"  OOF predictions:      {oof_path}")
    print(f"  Test predictions:     {test_path}")
    print(f"  Config:               {config_path}")
    print(f"  Final weight:         {final_model_path}")
    print(f"  Checkpoint directory: {checkpoint_dir}")
    print(f"  Elapsed:              {elapsed:.1f} s")


def parse_args():
    parser = argparse.ArgumentParser(description="Fixed final training for the selected PepBERT-LoRA configuration.")

    parser.add_argument("--train-csv", default="data/train_dataset.csv")
    parser.add_argument("--test-csv", default="data/test_dataset.csv")
    parser.add_argument("--seq-col", default="sequence")
    parser.add_argument("--label-col", default="label")

    parser.add_argument("--pretrained-dir", default="pretrain/PepBERT-large-UniParc")
    parser.add_argument("--output-dir", default="results/final/pepbert_lora")

    # Final parameters selected by OOF_MCC.
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--lr", type=float, default=3e-4)
    parser.add_argument("--dropout", type=float, default=0.2)
    parser.add_argument("--lora-r", type=int, default=32)
    parser.add_argument("--lora-alpha", type=int, default=64)
    parser.add_argument("--lora-dropout", type=float, default=0.05)
    parser.add_argument("--weight-decay", type=float, default=0.01)
    parser.add_argument("--pooling-mode", default="mean", choices=sorted(VALID_POOLING))
    parser.add_argument("--classifier-hidden-dim", type=int, default=64)
    parser.add_argument("--classifier-activation", default="gelu", choices=sorted(VALID_ACTIVATIONS))
    parser.add_argument("--target-modules", nargs="+", default=["w_q", "w_v"])

    parser.add_argument("--n-splits", type=int, default=5)
    parser.add_argument("--max-epochs", type=int, default=50)
    parser.add_argument("--patience", type=int, default=3)
    parser.add_argument("--min-delta", type=float, default=0.0)
    parser.add_argument("--max-length", type=int, default=24)
    parser.add_argument("--threshold", type=float, default=0.5)

    parser.add_argument("--grad-clip", type=float, default=1.0)
    parser.add_argument("--fp16", action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument("--cpu", action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument("--print-epoch", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--print-final-epoch", action=argparse.BooleanOptionalAction, default=True)

    return parser.parse_args()


if __name__ == "__main__":
    run_final(parse_args())
