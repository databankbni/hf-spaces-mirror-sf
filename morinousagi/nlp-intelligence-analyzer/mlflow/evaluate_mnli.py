# Evaluate roberta-large-mnli on a real MNLI validation split and track results with MLflow.
import mlflow
import time
import torch
import numpy as np
import matplotlib.pyplot as plt

from datasets import load_dataset
from transformers import AutoTokenizer, AutoModelForSequenceClassification
from sklearn.metrics import accuracy_score, f1_score, confusion_matrix


MODEL_NAME = "roberta-large-mnli"
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"


def evaluate():

    print("Loading MNLI dataset...")
    dataset = load_dataset("glue", "mnli", split="validation_matched")

    print("Loading model...")
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    model = AutoModelForSequenceClassification.from_pretrained(MODEL_NAME)
    model.to(DEVICE)
    model.eval()

    y_true = []
    y_pred = []

    start_time = time.time()

    for example in dataset.select(range(1000)):  # evaluate subset for speed

        inputs = tokenizer(
            example["premise"],
            example["hypothesis"],
            return_tensors="pt",
            truncation=True
        )

        inputs = {k: v.to(DEVICE) for k, v in inputs.items()}

        with torch.no_grad():
            outputs = model(**inputs)

        logits = outputs.logits
        
        prediction = torch.argmax(logits, dim=1).item()
        # -----------------------------------
        # Remap model labels to GLUE labels
        # Model roberta-large-mnli:
        # 0 = contradiction | 1 = neutral | 2 = entailment
        # GLUE:
        # 0 = entailment | 1 = neutral | 2 = contradiction
        # -----------------------------------

        label_remap = {
            0: 2,  # contradiction
            1: 1,  # neutral
            2: 0   # entailment
        }

        prediction = label_remap[prediction]


        y_true.append(example["label"])
        y_pred.append(prediction)

    end_time = time.time()

    accuracy = accuracy_score(y_true, y_pred)
    f1 = f1_score(y_true, y_pred, average="weighted")
    latency = (end_time - start_time) / len(y_true)

    return accuracy, f1, latency, y_true, y_pred


def save_confusion_matrix(cm):
    
    # GLUE: 0 = entailment | 1 = neutral | 2 = contradiction
    labels = ["ENTAILMENT", "NEUTRAL", "CONTRADICTION"]

    fig, ax = plt.subplots(figsize=(6, 6))

    im = ax.imshow(cm, interpolation="nearest")

    ax.set_xticks(range(len(labels)))
    ax.set_yticks(range(len(labels)))

    ax.set_xticklabels(labels, rotation=45)
    ax.set_yticklabels(labels)

    ax.set_xlabel("Predicted Label")
    ax.set_ylabel("True Label")


    # Add values inside cells
    for i in range(len(labels)):
        for j in range(len(labels)):
            ax.text(
                j,
                i,
                cm[i, j],
                ha="center",
                va="center"
            )

    plt.tight_layout()

    output_path = "confusion_matrix.png"

    plt.savefig(output_path)

    return output_path


if __name__ == "__main__":

    mlflow.set_experiment("MNLI_Evaluation")

    with mlflow.start_run():

        mlflow.log_param("model", MODEL_NAME)
        mlflow.log_param("dataset", "GLUE MNLI validation_matched")
        mlflow.log_param("samples", 1000)

        accuracy, f1, latency, y_true, y_pred = evaluate()

        cm = confusion_matrix(y_true, y_pred, labels=[0, 1, 2]
)
        cm_path = save_confusion_matrix(cm)

        mlflow.log_metric("accuracy", accuracy)
        mlflow.log_metric("f1_weighted", f1)
        mlflow.log_metric("avg_latency_per_sample_sec", latency)
        mlflow.log_artifact(cm_path)

        print("\nResults:")
        print("Accuracy:", accuracy)
        print("F1:", f1)
        print("Avg latency:", latency)