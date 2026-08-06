# -*- coding: utf-8 -*-
"""
ProtT5_LoRA_Final.py

Final fixed-run script for the selected ProtT5-LoRA C_low_rank_test configuration
used in the final Umami-Fusion three-PLM ensemble.

Selected configuration
----------------------
Backbone:
    pretrain/prot_t5_xl_half_uniref50-enc

ProtT5-LoRA C_low_rank_test:
    r4_a4_lr1e-4_drop0.3_loraDrop0.05_bs16_wd0.005
    target_modules = ["q", "v"]
    pooling = mean
    classifier = Dropout -> Linear(d_model, 64) -> GELU -> Linear(64, 2)
    max_length = 24

Training protocol
-----------------
1. 5-fold stratified CV on train_dataset.csv.
2. Each fold monitors validation loss and saves the lowest-validation-loss checkpoint.
3. OOF probabilities are generated from the best checkpoint of each fold.
4. The final model is retrained on all training data using round(mean(best_epoch)).
5. The independent test set is diagnostic only.

Outputs
-------
results/final/prott5_lora/
    metrics/
        prott5_lora_final_summary.csv
        prott5_lora_final_fold_summary.csv
    predictions/
        prott5_lora_final_oof_predictions.csv
        prott5_lora_final_test_predictions.csv
    histories/
        prott5_lora_final_fold_history.csv
        prott5_lora_final_full_retrain_history.csv
    configs/
        prott5_lora_final_config.csv
        prott5_lora_final_config.json
    checkpoints/
        fold1_best.pth ... fold5_best.pth
        final_full_model.pth

Notes
-----
The checkpoint stores only trainable parameters by default:
LoRA adapter weights + classifier head. The frozen ProtT5 backbone is loaded from
`pretrain/prot_t5_xl_half_uniref50-enc` when the model is rebuilt for prediction.

Run
---
python ProtT5_LoRA_Final.py

If batch_size=16 causes OOM, keep the effective batch size with gradient accumulation:
python ProtT5_LoRA_Final.py --batch-size 4 --grad-accum-steps 4 --eval-batch-size 16
"""

import argparse
import gc
import json
import os
import random
import re
import sys
import time
from typing import Dict, List

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from peft import LoraConfig, TaskType, get_peft_model
from sklearn.model_selection import StratifiedKFold
from torch.utils.data import DataLoader, TensorDataset
from transformers import T5EncoderModel, T5Tokenizer

from utils.seed import SEED, set_seed
from utils.metrics import caculate_metric



METRIC_NAMES = ["ACC", "PRE", "SE", "SP", "F1", "AUC", "MCC"]
MODEL_NAME = "ProtT5_LoRA_Final"
PROB_COL_OOF = "ProtT5_LoRA_OOF_Prob"
PROB_COL_TEST = "ProtT5_LoRA_Test_Prob"


def metric_to_dict(metric) -> Dict[str, float]:
    return {name: float(metric[idx]) for idx, name in enumerate(METRIC_NAMES)}


def format_metrics(metric, digits: int = 4) -> str:
    d = metric_to_dict(metric)
    return " | ".join([f"{name}={d[name]:.{digits}f}" for name in METRIC_NAMES])


def normalize_sequence(seq: str) -> str:
    seq = str(seq).upper().strip()
    seq = re.sub(r"\s+", "", seq)
    seq = re.sub(r"[UZOB]", "X", seq)
    return seq


def to_prott5_input(seq: str) -> str:
    return " ".join(list(normalize_sequence(seq)))


def load_dataframe(csv_path: str, seq_col: str = "sequence", label_col: str = "label"):
    if not os.path.exists(csv_path):
        raise FileNotFoundError(f"Data file not found: {csv_path}")
    df = pd.read_csv(csv_path)
    if seq_col not in df.columns:
        raise ValueError(f"Sequence column '{seq_col}' not found in {csv_path}. Columns={list(df.columns)}")
    if label_col not in df.columns:
        raise ValueError(f"Label column '{label_col}' not found in {csv_path}. Columns={list(df.columns)}")
    df = df[[seq_col, label_col]].dropna().reset_index(drop=True)
    df[seq_col] = df[seq_col].astype(str).map(normalize_sequence)
    df = df[df[seq_col] != ""].reset_index(drop=True)
    df[label_col] = df[label_col].astype(int)
    return df, df[seq_col].values, df[label_col].values


def report_sequence_quality(train_seqs, test_seqs):
    train_norm = np.asarray([normalize_sequence(x) for x in train_seqs], dtype=object)
    test_norm = np.asarray([normalize_sequence(x) for x in test_seqs], dtype=object)
    train_unique = set(train_norm)
    test_unique = set(test_norm)
    overlap = train_unique & test_unique
    print(f"Train duplicated sequences: {len(train_norm) - len(train_unique)}")
    print(f"Test duplicated sequences:  {len(test_norm) - len(test_unique)}")
    print(f"Train/Test overlap:         {len(overlap)}")
    print(f"Max train length:           {max(map(len, train_norm)) if len(train_norm) else 0}")
    print(f"Max test length:            {max(map(len, test_norm)) if len(test_norm) else 0}")
    if overlap:
        print("WARNING: train/test sequence overlap detected. First examples:")
        print(list(overlap)[:10])


def tokenize_to_tensors(sequences, tokenizer, max_length: int):
    processed = [to_prott5_input(seq) for seq in sequences]
    encoded = tokenizer.batch_encode_plus(
        processed,
        add_special_tokens=True,
        padding="max_length",
        truncation=True,
        max_length=int(max_length),
        return_tensors="pt",
    )
    return encoded["input_ids"], encoded["attention_mask"]


class AdaptiveClassifier(nn.Module):
    def __init__(self, input_dim: int, num_labels: int = 2, hidden_dim: int = 64, dropout: float = 0.3, activation: str = "gelu"):
        super().__init__()
        activation = str(activation).lower()
        if activation == "relu":
            act = nn.ReLU()
        elif activation == "gelu":
            act = nn.GELU()
        elif activation == "silu":
            act = nn.SiLU()
        elif activation == "leaky_relu":
            act = nn.LeakyReLU(negative_slope=0.01)
        else:
            raise ValueError(f"Unsupported activation: {activation}")
        self.layers = nn.Sequential(
            nn.Dropout(float(dropout)),
            nn.Linear(int(input_dim), int(hidden_dim)),
            act,
            nn.Linear(int(hidden_dim), int(num_labels)),
        )
        for layer in self.layers:
            if isinstance(layer, nn.Linear):
                nn.init.xavier_uniform_(layer.weight)
                if layer.bias is not None:
                    nn.init.zeros_(layer.bias)

    def forward(self, x):
        return self.layers(x)


class ProtT5ForCustomClassification(nn.Module):
    def __init__(
        self,
        pretrained_name: str,
        tokenizer,
        classifier_hidden_dim: int = 64,
        classifier_dropout: float = 0.3,
        classifier_activation: str = "gelu",
        torch_dtype=None,
        load_in_float32: bool = False,
    ):
        super().__init__()
        if torch_dtype is None:
            self.encoder = T5EncoderModel.from_pretrained(pretrained_name)
        else:
            self.encoder = T5EncoderModel.from_pretrained(pretrained_name, torch_dtype=torch_dtype)
        if load_in_float32:
            self.encoder = self.encoder.float()
        self.num_labels = 2
        self.pad_token_id = tokenizer.pad_token_id
        self.eos_token_id = tokenizer.eos_token_id
        input_dim = int(getattr(self.encoder.config, "d_model", 1024))
        self.classifier = AdaptiveClassifier(
            input_dim=input_dim,
            num_labels=2,
            hidden_dim=classifier_hidden_dim,
            dropout=classifier_dropout,
            activation=classifier_activation,
        )

    def get_residue_mask(self, input_ids, attention_mask):
        valid_mask = attention_mask.bool()
        if self.pad_token_id is not None:
            valid_mask = valid_mask & (input_ids != int(self.pad_token_id))
        if self.eos_token_id is not None:
            valid_mask = valid_mask & (input_ids != int(self.eos_token_id))
        zero_rows = valid_mask.sum(dim=1) == 0
        if zero_rows.any():
            valid_mask[zero_rows] = attention_mask.bool()[zero_rows]
        return valid_mask

    def mean_pooling(self, hidden_states, input_ids, attention_mask):
        residue_mask = self.get_residue_mask(input_ids, attention_mask)
        mask = residue_mask.unsqueeze(-1).to(hidden_states.device).float()
        hidden = hidden_states.float()
        return (hidden * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1e-9)

    def forward(self, input_ids=None, attention_mask=None, labels=None, **kwargs):
        outputs = self.encoder(input_ids=input_ids, attention_mask=attention_mask, return_dict=True)
        pooled = self.mean_pooling(outputs.last_hidden_state, input_ids, attention_mask)
        logits = self.classifier(pooled)
        loss = None
        if labels is not None:
            loss = nn.CrossEntropyLoss()(logits.view(-1, self.num_labels), labels.view(-1))
        return {"loss": loss, "logits": logits}


def clear_memory():
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


def parse_target_modules(value: str) -> List[str]:
    modules = [x.strip() for x in str(value).split(",") if x.strip()]
    if not modules:
        raise argparse.ArgumentTypeError("target modules cannot be empty. Example: q,v")
    return modules


def setup_model(pretrained_name, config, tokenizer, args, device):
    use_half_encoder = bool(args.fp16 and torch.cuda.is_available() and not args.cpu)
    torch_dtype = torch.float16 if use_half_encoder else None
    base_model = ProtT5ForCustomClassification(
        pretrained_name=pretrained_name,
        tokenizer=tokenizer,
        classifier_hidden_dim=config["classifier_hidden_dim"],
        classifier_dropout=config["dropout"],
        classifier_activation=config["activation"],
        torch_dtype=torch_dtype,
        load_in_float32=not use_half_encoder,
    )
    for p in base_model.encoder.parameters():
        p.requires_grad = False
    lora_config = LoraConfig(
        task_type=TaskType.FEATURE_EXTRACTION,
        inference_mode=False,
        r=int(config["lora_r"]),
        lora_alpha=int(config["lora_alpha"]),
        lora_dropout=float(args.lora_dropout),
        target_modules=list(config["target_modules"]),
        bias="none",
    )
    base_model.encoder = get_peft_model(base_model.encoder, lora_config)
    for p in base_model.classifier.parameters():
        p.requires_grad = True
    base_model.to(device)
    return base_model


def count_trainable_parameters(model):
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    total = sum(p.numel() for p in model.parameters())
    return trainable, total


def get_trainable_state_dict(model):
    trainable_names = {name for name, p in model.named_parameters() if p.requires_grad}
    full_state = model.state_dict()
    return {name: tensor.detach().cpu().clone() for name, tensor in full_state.items() if name in trainable_names}


def load_trainable_state_dict(model, state):
    missing, unexpected = model.load_state_dict(state, strict=False)
    if unexpected:
        print(f"WARNING: Unexpected keys when loading trainable state: {unexpected[:10]} ... total={len(unexpected)}")


def make_loader(input_ids, attention_mask, labels, indices, batch_size: int, shuffle: bool = False):
    labels_tensor = torch.tensor(labels[indices], dtype=torch.long)
    dataset = TensorDataset(input_ids[indices], attention_mask[indices], labels_tensor)
    return DataLoader(dataset, batch_size=int(batch_size), shuffle=shuffle, num_workers=0)


def metric_from_probs(labels, probs, threshold: float = 0.5):
    labels = np.asarray(labels).astype(int)
    probs = np.asarray(probs, dtype=np.float64)
    preds = (probs >= threshold).astype(int)
    metric, _, _ = caculate_metric(preds, labels, probs)
    return metric


def evaluate_loader(model, loader, device, threshold: float):
    model.eval()
    probs, labels_all = [], []
    total_loss = 0.0
    total_count = 0
    with torch.no_grad():
        for input_ids, attention_mask, labels in loader:
            input_ids = input_ids.to(device)
            attention_mask = attention_mask.to(device)
            labels = labels.to(device)
            outputs = model(input_ids=input_ids, attention_mask=attention_mask, labels=labels)
            logits = outputs["logits"]
            loss = outputs["loss"]
            batch_size = int(labels.size(0))
            total_loss += float(loss.item()) * batch_size
            total_count += batch_size
            prob = torch.softmax(logits.float(), dim=1)[:, 1]
            probs.append(prob.detach().cpu().numpy())
            labels_all.append(labels.detach().cpu().numpy())
    probs = np.concatenate(probs, axis=0)
    labels_all = np.concatenate(labels_all, axis=0)
    mean_loss = total_loss / max(1, total_count)
    metric = metric_from_probs(labels_all, probs, threshold=threshold)
    return probs, mean_loss, metric


def train_one_epoch(model, loader, optimizer, scaler, device, use_amp: bool, grad_clip: float, grad_accum_steps: int):
    model.train()
    total_loss = 0.0
    total_count = 0
    optimizer.zero_grad(set_to_none=True)
    grad_accum_steps = max(1, int(grad_accum_steps))
    for step, (input_ids, attention_mask, labels) in enumerate(loader, 1):
        input_ids = input_ids.to(device)
        attention_mask = attention_mask.to(device)
        labels = labels.to(device)
        with torch.amp.autocast("cuda", enabled=use_amp):
            outputs = model(input_ids=input_ids, attention_mask=attention_mask, labels=labels)
            loss = outputs["loss"] / grad_accum_steps
        scaler.scale(loss).backward()
        if step % grad_accum_steps == 0 or step == len(loader):
            scaler.unscale_(optimizer)
            if grad_clip > 0:
                nn.utils.clip_grad_norm_(model.parameters(), float(grad_clip))
            scaler.step(optimizer)
            scaler.update()
            optimizer.zero_grad(set_to_none=True)
        batch_size = int(labels.size(0))
        total_loss += float(loss.detach().item()) * grad_accum_steps * batch_size
        total_count += batch_size
    return total_loss / max(1, total_count)


def train_one_fold(train_ids, train_mask, y_train, tr_idx, va_idx, config, pretrained_name, tokenizer, args, device, fold, checkpoint_dir):
    train_loader = make_loader(train_ids, train_mask, y_train, tr_idx, config["batch_size"], shuffle=True)
    val_loader = make_loader(train_ids, train_mask, y_train, va_idx, args.eval_batch_size, shuffle=False)
    model = setup_model(pretrained_name, config, tokenizer, args, device)
    trainable, total = count_trainable_parameters(model)
    print(f"Fold {fold}: trainable parameters = {trainable:,} / {total:,} ({100.0 * trainable / max(1, total):.4f}%)")
    optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=float(config["lr"]), weight_decay=float(config["weight_decay"]))
    use_amp = bool(args.fp16 and torch.cuda.is_available() and not args.cpu)
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp)
    best_val_loss = float("inf")
    best_epoch = 0
    best_state = None
    best_train_loss = None
    wait = 0
    history_rows = []
    for epoch in range(1, args.max_epochs + 1):
        train_loss = train_one_epoch(model, train_loader, optimizer, scaler, device, use_amp, args.grad_clip, args.grad_accum_steps)
        val_probs, val_loss, val_metric = evaluate_loader(model, val_loader, device, args.threshold)
        history_rows.append({
            "Fold": fold, "Epoch": epoch, "Train_Loss": train_loss, "Valid_Loss": val_loss,
            "Valid_ACC": val_metric[0], "Valid_PRE": val_metric[1], "Valid_SE": val_metric[2],
            "Valid_SP": val_metric[3], "Valid_F1": val_metric[4], "Valid_AUC": val_metric[5], "Valid_MCC": val_metric[6],
        })
        if args.print_epoch:
            print(f"Fold {fold:02d} | Epoch {epoch:03d} | train_loss={train_loss:.5f} | valid_loss={val_loss:.5f} | valid_auc={val_metric[5]:.5f} | valid_mcc={val_metric[6]:.5f}")
        if val_loss < best_val_loss - args.min_delta:
            best_val_loss = val_loss
            best_epoch = epoch
            best_train_loss = train_loss
            best_state = get_trainable_state_dict(model)
            wait = 0
        else:
            wait += 1
        if wait >= args.patience:
            if args.print_epoch:
                print(f"Fold {fold:02d} early stopped at epoch {epoch}.")
            break
    if best_state is None:
        raise RuntimeError(f"Fold {fold}: no best state captured.")
    load_trainable_state_dict(model, best_state)
    val_probs, final_val_loss, final_val_metric = evaluate_loader(model, val_loader, device, args.threshold)
    fold_weight_path = os.path.join(checkpoint_dir, f"fold{fold}_best.pth")
    torch.save({
        "model_id": MODEL_NAME,
        "state_dict_trainable": best_state,
        "trial_config": config,
        "pretrained_name": pretrained_name,
        "best_epoch": best_epoch,
        "best_valid_loss": final_val_loss,
    }, fold_weight_path)
    print(f"Fold {fold} best | best_epoch={best_epoch} | best_train_loss={best_train_loss:.5f} | best_valid_loss={final_val_loss:.5f} | {format_metrics(final_val_metric)}")
    del model
    clear_memory()
    return {
        "val_probs": val_probs,
        "best_epoch": best_epoch,
        "best_train_loss": best_train_loss,
        "best_val_loss": final_val_loss,
        "fold_metric": final_val_metric,
        "history_rows": history_rows,
        "fold_weight_path": fold_weight_path,
    }


def train_full_and_predict_test(train_ids, train_mask, y_train, test_ids, test_mask, y_test, final_epochs, config, pretrained_name, tokenizer, args, device, checkpoint_dir):
    train_idx = np.arange(len(y_train))
    test_idx = np.arange(len(y_test))
    train_loader = make_loader(train_ids, train_mask, y_train, train_idx, config["batch_size"], shuffle=True)
    test_loader = make_loader(test_ids, test_mask, y_test, test_idx, args.eval_batch_size, shuffle=False)
    model = setup_model(pretrained_name, config, tokenizer, args, device)
    trainable, total = count_trainable_parameters(model)
    print(f"Final retrain: trainable parameters = {trainable:,} / {total:,} ({100.0 * trainable / max(1, total):.4f}%)")
    optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=float(config["lr"]), weight_decay=float(config["weight_decay"]))
    use_amp = bool(args.fp16 and torch.cuda.is_available() and not args.cpu)
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp)
    final_history_rows = []
    for epoch in range(1, int(final_epochs) + 1):
        train_loss = train_one_epoch(model, train_loader, optimizer, scaler, device, use_amp, args.grad_clip, args.grad_accum_steps)
        final_history_rows.append({"Epoch": epoch, "Train_Loss": train_loss})
        if args.print_final_epoch:
            print(f"Final retrain | Epoch {epoch:03d}/{final_epochs:03d} | train_loss={train_loss:.5f}")
    final_weight_path = os.path.join(checkpoint_dir, "final_full_model.pth")
    torch.save({
        "model_id": MODEL_NAME,
        "state_dict_trainable": get_trainable_state_dict(model),
        "trial_config": config,
        "pretrained_name": pretrained_name,
        "final_epochs": int(final_epochs),
    }, final_weight_path)
    test_probs, test_loss, _ = evaluate_loader(model, test_loader, device, args.threshold)
    del model
    clear_memory()
    return test_probs, test_loss, final_history_rows, final_weight_path


def build_summary_row(model_name, split, metric, extra=None):
    row = {"Model": model_name, "Split": split}
    row.update(metric_to_dict(metric))
    if extra:
        row.update(extra)
    return row


def print_metric_table(title: str, rows: List[Dict]):
    print("\n" + title)
    print("-" * len(title))
    df = pd.DataFrame(rows)
    display_cols = ["Model", "Split", "ACC", "PRE", "SE", "SP", "F1", "AUC", "MCC"]
    print(df[display_cols].to_string(index=False, float_format=lambda x: f"{x:.6f}"))


def run(args):
    set_seed(SEED)
    os.makedirs(args.output_dir, exist_ok=True)
    metric_dir = os.path.join(args.output_dir, "metrics")
    prediction_dir = os.path.join(args.output_dir, "predictions")
    history_dir = os.path.join(args.output_dir, "histories")
    checkpoint_dir = os.path.join(args.output_dir, "checkpoints")
    config_dir = os.path.join(args.output_dir, "configs")
    for d in [metric_dir, prediction_dir, history_dir, checkpoint_dir, config_dir]:
        os.makedirs(d, exist_ok=True)
    device = torch.device("cuda" if torch.cuda.is_available() and not args.cpu else "cpu")
    config = {
        "candidate_id": "C_low_rank_test",
        "candidate_note": "Selected final ProtT5 branch for the three-PLM weighted soft-voting ensemble.",
        "batch_size": args.batch_size,
        "eval_batch_size": args.eval_batch_size,
        "lr": args.lr,
        "dropout": args.dropout,
        "classifier_hidden_dim": args.classifier_hidden_dim,
        "activation": args.activation,
        "lora_r": args.lora_r,
        "lora_alpha": args.lora_alpha,
        "lora_dropout": args.lora_dropout,
        "target_modules": parse_target_modules(args.target_modules),
        "weight_decay": args.weight_decay,
        "grad_accum_steps": args.grad_accum_steps,
    }
    print("=" * 100)
    print("ProtT5-LoRA final fixed training")
    print(f"Device: {device}")
    print(f"Backbone: {args.pretrained_name}")
    print(f"Half encoder: {bool(args.fp16 and torch.cuda.is_available() and not args.cpu)}")
    print(f"Selected candidate: {config['candidate_id']}")
    print(f"Config: r{config['lora_r']}_a{config['lora_alpha']}_lr{config['lr']}_drop{config['dropout']}_bs{config['batch_size']}_accum{config['grad_accum_steps']}_wd{config['weight_decay']}_ldrop{config['lora_dropout']}_h{config['classifier_hidden_dim']}_{config['activation']}")
    print(f"Target modules: {config['target_modules']}")
    print("Early stopping monitor: validation loss")
    print("Metrics: ACC, PRE, SE, SP, F1, AUC, MCC")
    print("=" * 100)
    df_train, train_seqs, y_train = load_dataframe(args.train_csv, args.seq_col, args.label_col)
    df_test, test_seqs, y_test = load_dataframe(args.test_csv, args.seq_col, args.label_col)
    report_sequence_quality(train_seqs, test_seqs)
    if not os.path.exists(args.pretrained_name):
        raise FileNotFoundError(f"ProtT5 local folder not found: {args.pretrained_name}")
    tokenizer = T5Tokenizer.from_pretrained(args.pretrained_name, do_lower_case=False)
    if tokenizer.pad_token_id is None:
        raise ValueError("ProtT5 tokenizer has no pad_token_id. Please check tokenizer files.")
    print(f"\nTokenizing with max_length={args.max_length}")
    train_ids, train_mask = tokenize_to_tensors(train_seqs, tokenizer, args.max_length)
    test_ids, test_mask = tokenize_to_tensors(test_seqs, tokenizer, args.max_length)
    print(f"Train samples: {len(y_train)}")
    print(f"Test samples:  {len(y_test)}")
    print("=" * 100)
    skf = StratifiedKFold(n_splits=args.n_splits, shuffle=True, random_state=SEED)
    oof_probs = np.zeros(len(y_train), dtype=np.float64)
    oof_folds = np.zeros(len(y_train), dtype=np.int64)
    best_epochs, fold_metrics, fold_summary_rows, all_history_rows = [], [], [], []
    start_time = time.time()
    for fold, (tr_idx, va_idx) in enumerate(skf.split(train_seqs, y_train), 1):
        set_seed(SEED + fold)
        print("\n" + "=" * 100)
        print(f"Training fold {fold}/{args.n_splits}")
        print("=" * 100)
        result = train_one_fold(train_ids, train_mask, y_train, tr_idx, va_idx, config, args.pretrained_name, tokenizer, args, device, fold, checkpoint_dir)
        oof_probs[va_idx] = result["val_probs"]
        oof_folds[va_idx] = fold
        best_epochs.append(result["best_epoch"])
        fold_metrics.append(result["fold_metric"])
        all_history_rows.extend(result["history_rows"])
        row = {
            "Fold": fold,
            "Best_Epoch": result["best_epoch"],
            "Best_Train_Loss": result["best_train_loss"],
            "Best_Valid_Loss": result["best_val_loss"],
            "Fold_Weight_Path": result["fold_weight_path"],
        }
        row.update({f"Valid_{k}": v for k, v in metric_to_dict(result["fold_metric"]).items()})
        fold_summary_rows.append(row)
    fold_metrics_arr = np.asarray(fold_metrics)
    cv_mean = fold_metrics_arr.mean(axis=0)
    cv_std = fold_metrics_arr.std(axis=0)
    oof_metric = metric_from_probs(y_train, oof_probs, threshold=args.threshold)
    mean_best_epoch = max(1, int(round(float(np.mean(best_epochs)))))
    print("\n" + "=" * 100)
    print("5-fold CV finished.")
    print(f"Best epochs per fold: {best_epochs}")
    print(f"Mean best epoch used for full retraining: {mean_best_epoch}")
    print("=" * 100)
    set_seed(SEED)
    print("\n" + "=" * 100)
    print(f"Full retraining on all training data for {mean_best_epoch} epochs")
    print("=" * 100)
    test_probs, test_loss, final_history_rows, final_weight_path = train_full_and_predict_test(
        train_ids, train_mask, y_train, test_ids, test_mask, y_test, mean_best_epoch, config, args.pretrained_name, tokenizer, args, device, checkpoint_dir
    )
    test_metric = metric_from_probs(y_test, test_probs, threshold=args.threshold)
    elapsed = time.time() - start_time
    history_path = os.path.join(history_dir, "prott5_lora_final_fold_history.csv")
    pd.DataFrame(all_history_rows).to_csv(history_path, index=False)
    final_history_path = os.path.join(history_dir, "prott5_lora_final_full_retrain_history.csv")
    pd.DataFrame(final_history_rows).to_csv(final_history_path, index=False)
    fold_summary_path = os.path.join(metric_dir, "prott5_lora_final_fold_summary.csv")
    pd.DataFrame(fold_summary_rows).to_csv(fold_summary_path, index=False)
    trial_name = f"poolmean_r{config['lora_r']}_a{config['lora_alpha']}_lr{config['lr']}_drop{config['dropout']}_ldrop{args.lora_dropout}_bs{config['batch_size']}_accum{config['grad_accum_steps']}_wd{config['weight_decay']}_h{config['classifier_hidden_dim']}_{config['activation']}"
    oof_df = df_train.copy()
    oof_df["Model"] = MODEL_NAME
    oof_df["Trial"] = trial_name
    oof_df["Fold"] = oof_folds
    oof_df[PROB_COL_OOF] = oof_probs
    oof_path = os.path.join(prediction_dir, "prott5_lora_final_oof_predictions.csv")
    oof_df.to_csv(oof_path, index=False)
    test_df = df_test.copy()
    test_df["Model"] = MODEL_NAME
    test_df["Trial"] = trial_name
    test_df[PROB_COL_TEST] = test_probs
    test_path = os.path.join(prediction_dir, "prott5_lora_final_test_predictions.csv")
    test_df.to_csv(test_path, index=False)
    config_path = os.path.join(config_dir, "prott5_lora_final_config.csv")
    pd.DataFrame([{
        "model_id": MODEL_NAME,
        "candidate_id": config["candidate_id"],
        "candidate_note": config["candidate_note"],
        "trial_name": trial_name,
        "pretrained_name": args.pretrained_name,
        "batch_size": config["batch_size"],
        "eval_batch_size": config["eval_batch_size"],
        "grad_accum_steps": config["grad_accum_steps"],
        "lr": config["lr"],
        "dropout": config["dropout"],
        "classifier_hidden_dim": config["classifier_hidden_dim"],
        "activation": config["activation"],
        "lora_r": config["lora_r"],
        "lora_alpha": config["lora_alpha"],
        "lora_dropout": args.lora_dropout,
        "target_modules": ",".join(config["target_modules"]),
        "weight_decay": config["weight_decay"],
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
        "final_weight_path": final_weight_path,
        "elapsed_seconds": round(elapsed, 1),
        "metric_dir": metric_dir,
        "prediction_dir": prediction_dir,
        "history_dir": history_dir,
        "checkpoint_dir": checkpoint_dir,
        "config_dir": config_dir,
    }]).to_csv(config_path, index=False)

    config_json_path = os.path.join(config_dir, "prott5_lora_final_config.json")
    config_payload = {
        "model_id": MODEL_NAME,
        "candidate_id": config["candidate_id"],
        "candidate_note": config["candidate_note"],
        "trial_name": trial_name,
        "pretrained_name": args.pretrained_name,
        "hyperparameters": {
            "batch_size": config["batch_size"],
            "eval_batch_size": config["eval_batch_size"],
            "grad_accum_steps": config["grad_accum_steps"],
            "lr": config["lr"],
            "dropout": config["dropout"],
            "classifier_hidden_dim": config["classifier_hidden_dim"],
            "activation": config["activation"],
            "lora_r": config["lora_r"],
            "lora_alpha": config["lora_alpha"],
            "lora_dropout": config["lora_dropout"],
            "target_modules": config["target_modules"],
            "weight_decay": config["weight_decay"],
            "max_length": args.max_length,
            "threshold": args.threshold,
            "fp16": args.fp16,
        },
        "training_protocol": {
            "n_splits": args.n_splits,
            "max_epochs": args.max_epochs,
            "patience": args.patience,
            "min_delta": args.min_delta,
            "best_epochs": [int(x) for x in best_epochs],
            "mean_best_epoch": int(mean_best_epoch),
        },
        "outputs": {
            "summary_path": os.path.join(metric_dir, "prott5_lora_final_summary.csv"),
            "fold_summary_path": fold_summary_path,
            "history_path": history_path,
            "final_history_path": final_history_path,
            "oof_path": oof_path,
            "test_path": test_path,
            "final_weight_path": final_weight_path,
            "checkpoint_dir": checkpoint_dir,
        },
        "elapsed_seconds": round(elapsed, 1),
    }
    with open(config_json_path, "w", encoding="utf-8") as f:
        json.dump(config_payload, f, ensure_ascii=False, indent=2)

    summary_rows = []
    cv_row = {"Model": MODEL_NAME, "Split": "5Fold_CV_Mean"}
    cv_row.update(metric_to_dict(cv_mean))
    summary_rows.append(cv_row)
    cv_std_row = {"Model": MODEL_NAME, "Split": "5Fold_CV_Std"}
    cv_std_row.update(metric_to_dict(cv_std))
    summary_rows.append(cv_std_row)
    summary_rows.append(build_summary_row(MODEL_NAME, "OOF", oof_metric))
    summary_rows.append(build_summary_row(MODEL_NAME, "Independent_Test", test_metric, extra={"Test_Loss": test_loss}))
    summary_path = os.path.join(metric_dir, "prott5_lora_final_summary.csv")
    pd.DataFrame(summary_rows).to_csv(summary_path, index=False)
    print("\n" + "=" * 100)
    print("Final results")
    print("=" * 100)
    print_metric_table("5-fold CV mean / std, OOF, and independent test", summary_rows)
    print("\nSaved files:")
    print(f"  Summary:              {summary_path}")
    print(f"  Fold summary:         {fold_summary_path}")
    print(f"  Fold train history:   {history_path}")
    print(f"  Final train history:  {final_history_path}")
    print(f"  OOF predictions:      {oof_path}")
    print(f"  Test predictions:     {test_path}")
    print(f"  Config CSV:           {config_path}")
    print(f"  Config JSON:          {config_json_path}")
    print(f"  Final weight:         {final_weight_path}")
    print(f"  Checkpoint directory: {checkpoint_dir}")
    print(f"  Elapsed:              {elapsed:.1f} s")


def parse_args():
    parser = argparse.ArgumentParser(description="ProtT5-LoRA training for binary umami peptide prediction.")
    parser.add_argument("--train-csv", default="data/train_dataset.csv")
    parser.add_argument("--test-csv", default="data/test_dataset.csv")
    parser.add_argument("--seq-col", default="sequence")
    parser.add_argument("--label-col", default="label")
    parser.add_argument("--pretrained-name", default="pretrain/prot_t5_xl_half_uniref50-enc")
    parser.add_argument("--output-dir", default="results/final/prott5_lora")
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--eval-batch-size", type=int, default=32)
    parser.add_argument("--grad-accum-steps", type=int, default=1)
    parser.add_argument("--lr", type=float, default=1e-4)
    parser.add_argument("--dropout", type=float, default=0.3)
    parser.add_argument("--classifier-hidden-dim", type=int, default=64)
    parser.add_argument("--activation", default="gelu", choices=["relu", "gelu", "silu", "leaky_relu"])
    parser.add_argument("--lora-r", type=int, default=4)
    parser.add_argument("--lora-alpha", type=int, default=4)
    parser.add_argument("--lora-dropout", type=float, default=0.05)
    parser.add_argument("--target-modules", default="q,v", help="Comma-separated LoRA target modules. For T5 usually q,v.")
    parser.add_argument("--weight-decay", type=float, default=0.005)
    parser.add_argument("--n-splits", type=int, default=5)
    parser.add_argument("--max-epochs", type=int, default=50)
    parser.add_argument("--patience", type=int, default=3)
    parser.add_argument("--min-delta", type=float, default=0.0)
    parser.add_argument("--max-length", type=int, default=24)
    parser.add_argument("--threshold", type=float, default=0.5)
    parser.add_argument("--grad-clip", type=float, default=1.0)
    parser.add_argument("--fp16", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--cpu", action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument("--print-epoch", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--print-final-epoch", action=argparse.BooleanOptionalAction, default=False)
    return parser.parse_args()


if __name__ == "__main__":
    run(parse_args())
