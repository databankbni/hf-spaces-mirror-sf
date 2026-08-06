import json
import pickle
import re

import gradio as gr
import numpy as np
from tensorflow.keras.models import load_model
from tensorflow.keras.preprocessing.sequence import pad_sequences

# Load model
model = load_model("best_model.keras")

with open("tokenizer.pkl", "rb") as f:
    tokenizer = pickle.load(f)

with open("deploy_config.json", "r") as f:
    config = json.load(f)

max_len = config["max_len"]
idx_to_label = {int(k): v for k, v in config["idx_to_label"].items()}
label_names = {int(k): v for k, v in config["label_names"].items()}


def clean_text(text):
    text = text.lower()
    text = re.sub(r"http\S+|www\S+|@\w+|#", "", text)
    text = re.sub(r"[^a-z\s]", "", text)
    return text.strip()


def predict(text):
    cleaned = clean_text(text)

    seq = tokenizer.texts_to_sequences([cleaned])

    padded = pad_sequences(
        seq,
        maxlen=max_len,
        padding="post",
        truncating="post",
    )

    pred = model.predict(padded, verbose=0)[0]

    idx = int(np.argmax(pred))

    original = int(idx_to_label[idx])

    return {
        "Prediction": label_names[original],
        "Confidence": float(pred[idx]),
        "Cleaned Text": cleaned,
    }


demo = gr.Interface(
    fn=predict,
    inputs=gr.Textbox(
        lines=4,
        placeholder="Enter text..."
    ),
    outputs="json",
    title="Hate Speech Detection",
    description="Real-Time Text Classification using LSTM",
)

demo.launch(server_name="0.0.0.0")