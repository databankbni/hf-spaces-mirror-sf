# -*- coding: utf-8 -*-
"""
ESM2-LoRA-Final.py

Final fixed-run script for the selected ESM2-t12 LoRA configuration.
This script runs 5-fold CV, saves OOF probabilities for ensemble learning,
re-trains on the full training set, and evaluates the independent test set.

Best configuration
------------------
Backbone:
    pretrain/esm2_t12_35M_UR50D

ESM2-LoRA:
    r16_a16_lr0.0001_drop0.5_bs16_wd0.01
    lora_dropout = 0.10
    target_modules = ["query", "value"]

Training protocol
-----------------
1. 5-fold stratified CV.
2. Each fold monitors validation loss.
3. The best fold checkpoint is the lowest validation-loss checkpoint.
4. OOF probabilities are generated from the best checkpoint of each fold.
5. The final independent-test model is retrained on the full training set using
   mean(best_epoch across folds), matching the search protocol.
6. Independent test is diagnostic only.

Printed metrics
---------------
The script prints the complete 7 metrics:
    ACC, PRE, SE, SP, F1, AUC, MCC

Outputs
-------
results/final/esm2_lora/
    metrics/
        esm2_lora_final_summary.csv
        esm2_lora_final_fold_summary.csv
    predictions/
        esm2_lora_final_oof_predictions.csv
        esm2_lora_final_test_predictions.csv
    histories/
        esm2_lora_final_fold_history.csv
        esm2_lora_final_full_retrain_history.csv
    configs/
        esm2_lora_final_config.csv
    checkpoints/
        fold*_best.pth
        final_full_model.pth
"""

import argparse
import copy
import gc
import os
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
from transformers import EsmModel, EsmTokenizer

try:
    from utils.seed import SEED, set_seed
    from utils.metrics import caculate_metric
except ImportError:
    try:
        from seed import SEED, set_seed
        from metrics import caculate_metric
    except ImportError:
        print("Could not import utils/seed.py or utils/metrics.py from the project.")
        sys.exit(1)


METRIC_NAMES = ["ACC", "PRE", "SE", "SP", "F1", "AUC", "MCC"]


def metric_to_dict(metric) -> Dict[str, float]:
    return {name: float(metric[idx]) for idx, name in enumerate(METRIC_NAMES)}


def format_metrics(metric, digits: int = 4) -> str:
    d = metric_to_dict(metric)
    return " | ".join([f"{name}={d[name]:.{digits}f}" for name in METRIC_NAMES])


def load_dataframe(csv_path: str, seq_col: str = "sequence", label_col: str = "label"):
    if not os.path.exists(csv_path):
        raise FileNotFoundError(f"Data file not found: {csv_path}")

    df = pd.read_csv(csv_path)
    if seq_col not in df.columns:
        raise ValueError(f"Sequence column '{seq_col}' not found in {csv_path}")
    if label_col not in df.columns:
        raise ValueError(f"Label column '{label_col}' not found in {csv_path}")

    df = df[[seq_col, label_col]].dropna().reset_index(drop=True)
    df[seq_col] = df[seq_col].astype(str).str.upper().str.strip()
    df = df[df[seq_col] != ""].reset_index(drop=True)
    df[label_col] = df[label_col].astype(int)

    return df, df[seq_col].values, df[label_col].values


def report_sequence_quality(train_seqs, test_seqs):
    train_norm = np.asarray([str(x).upper().strip() for x in train_seqs], dtype=object)
    test_norm = np.asarray([str(x).upper().strip() for x in test_seqs], dtype=object)

    train_unique = set(train_norm)
    test_unique = set(test_norm)
    overlap = train_unique & test_unique

    print(f"Train duplicated sequences: {len(train_norm) - len(train_unique)}")
    print(f"Test duplicated sequences:  {len(test_norm) - len(test_unique)}")
    print(f"Train/Test overlap:         {len(overlap)}")
    if overlap:
        print("WARNING: train/test sequence overlap detected. First examples:")
        print(list(overlap)[:10])


def tokenize_to_tensors(sequences, tokenizer, max_length: int):
    encoded = tokenizer(
        list(sequences),
        padding="max_length",
        truncation=True,
        max_length=max_length,
        return_tensors="pt",
    )
    return encoded["input_ids"], encoded["attention_mask"]


class AdaptiveClassifier(nn.Module):
    def __init__(self, input_dim: int, num_labels: int = 2, dropout: float = 0.5):
        super().__init__()
        self.layers = nn.Sequential(
            nn.Dropout(dropout),
            nn.Linear(input_dim, 64),
            nn.GELU(),
            nn.Linear(64, num_labels),
        )
        for layer in self.layers:
            if isinstance(layer, nn.Linear):
                nn.init.xavier_uniform_(layer.weight)
                if layer.bias is not None:
                    nn.init.zeros_(layer.bias)

    def forward(self, x):
        return self.layers(x)


class ESM2ForCustomClassification(nn.Module):
    def __init__(self, pretrained_name, dropout=0.5, pad_token_id=None, cls_token_id=None, eos_token_id=None):
        super().__init__()
        self.esm = EsmModel.from_pretrained(pretrained_name, add_pooling_layer=False)
        self.num_labels = 2
        self.classifier = AdaptiveClassifier(
            input_dim=self.esm.config.hidden_size,
            num_labels=2,
            dropout=dropout,
        )
        self.pad_token_id = pad_token_id
        self.cls_token_id = cls_token_id
        self.eos_token_id = eos_token_id

    @property
    def config(self):
        return self.esm.config

    def get_residue_mask(self, input_ids, attention_mask):
        valid_mask = attention_mask.bool()
        for token_id in [self.pad_token_id, self.cls_token_id, self.eos_token_id]:
            if token_id is not None:
                valid_mask = valid_mask & (input_ids != int(token_id))
        zero_rows = valid_mask.sum(dim=1) == 0
        if zero_rows.any():
            valid_mask[zero_rows] = attention_mask.bool()[zero_rows]
        return valid_mask

    def mean_pooling(self, hidden_states, input_ids, attention_mask):
        residue_mask = self.get_residue_mask(input_ids, attention_mask)
        mask_expanded = residue_mask.unsqueeze(-1).expand(hidden_states.size()).float()
        sum_embeddings = torch.sum(hidden_states * mask_expanded, dim=1)
        sum_mask = torch.clamp(mask_expanded.sum(dim=1), min=1e-9)
        return sum_embeddings / sum_mask

    def forward(self, input_ids=None, attention_mask=None, labels=None, **kwargs):
        outputs = self.esm(input_ids=input_ids, attention_mask=attention_mask, return_dict=True)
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


def setup_model(pretrained_name, config, tokenizer, lora_dropout: float):
    base_model = ESM2ForCustomClassification(
        pretrained_name=pretrained_name,
        dropout=config["dropout"],
        pad_token_id=tokenizer.pad_token_id,
        cls_token_id=tokenizer.cls_token_id,
        eos_token_id=tokenizer.eos_token_id,
    )

    if len(tokenizer) != base_model.esm.get_input_embeddings().num_embeddings:
        base_model.esm.resize_token_embeddings(len(tokenizer))

    lora_config = LoraConfig(
        task_type=TaskType.SEQ_CLS,
        inference_mode=False,
        r=int(config["lora_r"]),
        lora_alpha=int(config["lora_alpha"]),
        lora_dropout=float(lora_dropout),
        target_modules=["query", "value"],
        bias="none",
        modules_to_save=["classifier"],
    )

    model = get_peft_model(base_model, lora_config)
    return model


def make_loader(input_ids, attention_mask, labels, indices, batch_size: int, shuffle: bool = False):
    labels_tensor = torch.tensor(labels[indices], dtype=torch.long)
    dataset = TensorDataset(input_ids[indices], attention_mask[indices], labels_tensor)
    return DataLoader(dataset, batch_size=batch_size, shuffle=shuffle)


def metric_from_probs(labels, probs, threshold: float = 0.5):
    labels = np.asarray(labels).astype(int)
    probs = np.asarray(probs, dtype=np.float64)
    preds = (probs >= threshold).astype(int)
    metric, _, _ = caculate_metric(preds, labels, probs)
    return metric


def evaluate_loader(model, loader, device, threshold: float):
    model.eval()

    probs = []
    labels_all = []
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

            batch_size = labels.size(0)
            total_loss += float(loss.item()) * batch_size
            total_count += batch_size

            prob = torch.softmax(logits, dim=1)[:, 1]
            probs.append(prob.detach().cpu().numpy())
            labels_all.append(labels.detach().cpu().numpy())

    probs = np.concatenate(probs, axis=0)
    labels_all = np.concatenate(labels_all, axis=0)
    mean_loss = total_loss / max(1, total_count)
    metric = metric_from_probs(labels_all, probs, threshold=threshold)

    return probs, mean_loss, metric


def train_one_epoch(model, loader, optimizer, scaler, device, use_amp: bool, grad_clip: float):
    model.train()

    total_loss = 0.0
    total_count = 0

    for input_ids, attention_mask, labels in loader:
        input_ids = input_ids.to(device)
        attention_mask = attention_mask.to(device)
        labels = labels.to(device)

        optimizer.zero_grad(set_to_none=True)

        with torch.amp.autocast("cuda", enabled=use_amp):
            outputs = model(input_ids=input_ids, attention_mask=attention_mask, labels=labels)
            loss = outputs["loss"]

        scaler.scale(loss).backward()
        scaler.unscale_(optimizer)

        if grad_clip > 0:
            nn.utils.clip_grad_norm_(model.parameters(), grad_clip)

        scaler.step(optimizer)
        scaler.update()

        batch_size = labels.size(0)
        total_loss += float(loss.detach().item()) * batch_size
        total_count += batch_size

    return total_loss / max(1, total_count)


def train_one_fold(train_ids, train_mask, y_train, tr_idx, va_idx, config, pretrained_name, tokenizer, args, device, fold, checkpoint_dir):
    train_loader = make_loader(train_ids, train_mask, y_train, tr_idx, config["batch_size"], shuffle=True)
    val_loader = make_loader(train_ids, train_mask, y_train, va_idx, config["batch_size"] * 2, shuffle=False)

    model = setup_model(pretrained_name, config, tokenizer, args.lora_dropout).to(device)
    optimizer = torch.optim.AdamW(
        model.parameters(),
        lr=config["lr"],
        weight_decay=config["weight_decay"],
    )

    use_amp = bool(args.fp16 and torch.cuda.is_available() and not args.cpu)
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp)

    best_val_loss = float("inf")
    best_epoch = 0
    best_state = None
    best_train_loss = None
    wait = 0
    history_rows = []

    for epoch in range(1, args.max_epochs + 1):
        train_loss = train_one_epoch(
            model=model,
            loader=train_loader,
            optimizer=optimizer,
            scaler=scaler,
            device=device,
            use_amp=use_amp,
            grad_clip=args.grad_clip,
        )
        val_probs, val_loss, val_metric = evaluate_loader(
            model=model,
            loader=val_loader,
            device=device,
            threshold=args.threshold,
        )

        history_rows.append(
            {
                "Fold": fold,
                "Epoch": epoch,
                "Train_Loss": train_loss,
                "Valid_Loss": val_loss,
                "Valid_ACC": val_metric[0],
                "Valid_PRE": val_metric[1],
                "Valid_SE": val_metric[2],
                "Valid_SP": val_metric[3],
                "Valid_F1": val_metric[4],
                "Valid_AUC": val_metric[5],
                "Valid_MCC": val_metric[6],
            }
        )

        if args.print_epoch:
            print(
                f"Fold {fold:02d} | Epoch {epoch:03d} | "
                f"train_loss={train_loss:.5f} | valid_loss={val_loss:.5f} | "
                f"valid_auc={val_metric[5]:.5f}"
            )

        improved = val_loss < best_val_loss - args.min_delta
        if improved:
            best_val_loss = val_loss
            best_epoch = epoch
            best_train_loss = train_loss
            best_state = copy.deepcopy(model.state_dict())
            wait = 0
        else:
            wait += 1

        if wait >= args.patience:
            if args.print_epoch:
                print(f"Fold {fold:02d} early stopped at epoch {epoch}.")
            break

    if best_state is None:
        raise RuntimeError(f"Fold {fold}: early stopping did not capture a best model state.")

    model.load_state_dict(best_state)
    val_probs, final_val_loss, final_val_metric = evaluate_loader(
        model=model,
        loader=val_loader,
        device=device,
        threshold=args.threshold,
    )

    fold_weight_path = os.path.join(checkpoint_dir, f"fold{fold}_best.pth")
    torch.save(best_state, fold_weight_path)

    print(
        f"Fold {fold} best | best_epoch={best_epoch} | "
        f"best_train_loss={best_train_loss:.5f} | best_valid_loss={final_val_loss:.5f} | "
        f"{format_metrics(final_val_metric)}"
    )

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
    test_loader = make_loader(test_ids, test_mask, y_test, test_idx, config["batch_size"] * 2, shuffle=False)

    model = setup_model(pretrained_name, config, tokenizer, args.lora_dropout).to(device)
    optimizer = torch.optim.AdamW(
        model.parameters(),
        lr=config["lr"],
        weight_decay=config["weight_decay"],
    )

    use_amp = bool(args.fp16 and torch.cuda.is_available() and not args.cpu)
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp)

    final_history_rows = []

    for epoch in range(1, final_epochs + 1):
        train_loss = train_one_epoch(
            model=model,
            loader=train_loader,
            optimizer=optimizer,
            scaler=scaler,
            device=device,
            use_amp=use_amp,
            grad_clip=args.grad_clip,
        )

        final_history_rows.append({"Epoch": epoch, "Train_Loss": train_loss})

        if args.print_final_epoch:
            print(f"Final retrain | Epoch {epoch:03d}/{final_epochs:03d} | train_loss={train_loss:.5f}")

    final_weight_path = os.path.join(checkpoint_dir, "final_full_model.pth")
    torch.save(model.state_dict(), final_weight_path)

    test_probs, test_loss, _ = evaluate_loader(
        model=model,
        loader=test_loader,
        device=device,
        threshold=args.threshold,
    )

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
        "batch_size": args.batch_size,
        "lr": args.lr,
        "dropout": args.dropout,
        "lora_r": args.lora_r,
        "lora_alpha": args.lora_alpha,
        "weight_decay": args.weight_decay,
    }

    print("=" * 100)
    print("ESM2-t12 LoRA final fixed training")
    print(f"Device: {device}")
    print(f"Backbone: {args.pretrained_name}")
    print(
        "Best config: "
        f"r{config['lora_r']}_a{config['lora_alpha']}_lr{config['lr']}"
        f"_drop{config['dropout']}_bs{config['batch_size']}_wd{config['weight_decay']}"
        f"_loraDrop{args.lora_dropout}"
    )
    print("Early stopping monitor: validation loss")
    print("Metrics: ACC, PRE, SE, SP, F1, AUC, MCC")
    print("=" * 100)

    df_train, train_seqs, y_train = load_dataframe(args.train_csv, args.seq_col, args.label_col)
    df_test, test_seqs, y_test = load_dataframe(args.test_csv, args.seq_col, args.label_col)

    report_sequence_quality(train_seqs, test_seqs)

    tokenizer = EsmTokenizer.from_pretrained(args.pretrained_name)
    if tokenizer.pad_token_id is None:
        tokenizer.add_special_tokens({"pad_token": "[PAD]"})

    print(f"\nTokenizing with max_length={args.max_length}")
    train_ids, train_mask = tokenize_to_tensors(train_seqs, tokenizer, args.max_length)
    test_ids, test_mask = tokenize_to_tensors(test_seqs, tokenizer, args.max_length)

    print(f"Train samples: {len(y_train)}")
    print(f"Test samples:  {len(y_test)}")
    print("=" * 100)

    skf = StratifiedKFold(n_splits=args.n_splits, shuffle=True, random_state=SEED)

    oof_probs = np.zeros(len(y_train), dtype=np.float64)
    oof_folds = np.zeros(len(y_train), dtype=np.int64)
    best_epochs = []
    fold_metrics = []
    fold_summary_rows = []
    all_history_rows = []

    start_time = time.time()

    for fold, (tr_idx, va_idx) in enumerate(skf.split(train_seqs, y_train), 1):
        set_seed(SEED + fold)

        print("\n" + "=" * 100)
        print(f"Training fold {fold}/{args.n_splits}")
        print("=" * 100)

        result = train_one_fold(
            train_ids=train_ids,
            train_mask=train_mask,
            y_train=y_train,
            tr_idx=tr_idx,
            va_idx=va_idx,
            config=config,
            pretrained_name=args.pretrained_name,
            tokenizer=tokenizer,
            args=args,
            device=device,
            fold=fold,
            checkpoint_dir=checkpoint_dir,
        )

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
        train_ids=train_ids,
        train_mask=train_mask,
        y_train=y_train,
        test_ids=test_ids,
        test_mask=test_mask,
        y_test=y_test,
        final_epochs=mean_best_epoch,
        config=config,
        pretrained_name=args.pretrained_name,
        tokenizer=tokenizer,
        args=args,
        device=device,
        checkpoint_dir=checkpoint_dir,
    )

    test_metric = metric_from_probs(y_test, test_probs, threshold=args.threshold)
    elapsed = time.time() - start_time

    history_df = pd.DataFrame(all_history_rows)
    history_path = os.path.join(history_dir, "esm2_lora_final_fold_history.csv")
    history_df.to_csv(history_path, index=False)

    final_history_df = pd.DataFrame(final_history_rows)
    final_history_path = os.path.join(history_dir, "esm2_lora_final_full_retrain_history.csv")
    final_history_df.to_csv(final_history_path, index=False)

    fold_summary_df = pd.DataFrame(fold_summary_rows)
    fold_summary_path = os.path.join(metric_dir, "esm2_lora_final_fold_summary.csv")
    fold_summary_df.to_csv(fold_summary_path, index=False)

    trial_name = (
        f"poolmean_r{config['lora_r']}_a{config['lora_alpha']}"
        f"_lr{config['lr']}_drop{config['dropout']}"
        f"_ldrop{args.lora_dropout}_bs{config['batch_size']}_wd{config['weight_decay']}"
    )

    oof_df = df_train.copy()
    oof_df["Model"] = "ESM2_LoRA_Final"
    oof_df["Trial"] = trial_name
    oof_df["Fold"] = oof_folds
    oof_df["ESM2_LoRA_OOF_Prob"] = oof_probs
    oof_path = os.path.join(prediction_dir, "esm2_lora_final_oof_predictions.csv")
    oof_df.to_csv(oof_path, index=False)

    test_df = df_test.copy()
    test_df["Model"] = "ESM2_LoRA_Final"
    test_df["Trial"] = trial_name
    test_df["ESM2_LoRA_Test_Prob"] = test_probs
    test_path = os.path.join(prediction_dir, "esm2_lora_final_test_predictions.csv")
    test_df.to_csv(test_path, index=False)

    config_df = pd.DataFrame(
        [
            {
                "model_id": "ESM2_LoRA_Final",
                "trial_name": trial_name,
                "pretrained_name": args.pretrained_name,
                "batch_size": config["batch_size"],
                "lr": config["lr"],
                "dropout": config["dropout"],
                "lora_r": config["lora_r"],
                "lora_alpha": config["lora_alpha"],
                "lora_dropout": args.lora_dropout,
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
            }
        ]
    )
    config_path = os.path.join(config_dir, "esm2_lora_final_config.csv")
    config_df.to_csv(config_path, index=False)

    summary_rows = []

    cv_row = {"Model": "ESM2_LoRA_Final", "Split": "5Fold_CV_Mean"}
    cv_row.update(metric_to_dict(cv_mean))
    summary_rows.append(cv_row)

    cv_std_row = {"Model": "ESM2_LoRA_Final", "Split": "5Fold_CV_Std"}
    cv_std_row.update(metric_to_dict(cv_std))
    summary_rows.append(cv_std_row)

    summary_rows.append(build_summary_row("ESM2_LoRA_Final", "OOF", oof_metric))
    summary_rows.append(
        build_summary_row(
            "ESM2_LoRA_Final",
            "Independent_Test",
            test_metric,
            extra={"Test_Loss": test_loss},
        )
    )

    summary_df = pd.DataFrame(summary_rows)
    summary_path = os.path.join(metric_dir, "esm2_lora_final_summary.csv")
    summary_df.to_csv(summary_path, index=False)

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
    print(f"  Config:               {config_path}")
    print(f"  Final weight:         {final_weight_path}")
    print(f"  Checkpoint directory: {checkpoint_dir}")
    print(f"  Elapsed:              {elapsed:.1f} s")


def parse_args():
    parser = argparse.ArgumentParser(description="Final fixed training for the selected ESM2-t12 LoRA configuration.")

    parser.add_argument("--train-csv", default="data/train_dataset.csv")
    parser.add_argument("--test-csv", default="data/test_dataset.csv")
    parser.add_argument("--seq-col", default="sequence")
    parser.add_argument("--label-col", default="label")

    parser.add_argument("--pretrained-name", default="pretrain/esm2_t12_35M_UR50D")
    parser.add_argument("--output-dir", default="results/final/esm2_lora")

    # Final parameters selected by OOF_MCC from ESM2-t12 LoRA search.
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--lr", type=float, default=0.0001)
    parser.add_argument("--dropout", type=float, default=0.5)
    parser.add_argument("--lora-r", type=int, default=16)
    parser.add_argument("--lora-alpha", type=int, default=16)
    parser.add_argument("--lora-dropout", type=float, default=0.10)
    parser.add_argument("--weight-decay", type=float, default=0.01)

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
    parser.add_argument("--print-final-epoch", action=argparse.BooleanOptionalAction, default=True)

    return parser.parse_args()


if __name__ == "__main__":
    run(parse_args())
