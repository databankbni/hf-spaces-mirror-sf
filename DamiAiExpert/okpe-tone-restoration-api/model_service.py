import json
import pickle
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import tensorflow as tf
from tensorflow.keras.layers import Bidirectional, Dense, Dropout, Embedding, Input, LSTM, TimeDistributed
from tensorflow.keras.models import Model
from tensorflow.keras.preprocessing.sequence import pad_sequences


ARTIFACT_DIR = Path(__file__).resolve().parent / "model_artifacts"


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFC", str(text))
    text = text.replace("\\", " ")
    text = text.replace("\u00a0", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def extract_graphemes(text: str) -> list[str]:
    text = unicodedata.normalize("NFD", str(text))
    graphemes: list[str] = []
    for char in text:
        if unicodedata.category(char).startswith("M"):
            if graphemes:
                graphemes[-1] += char
            else:
                graphemes.append(char)
        else:
            graphemes.append(char)
    return [unicodedata.normalize("NFC", grapheme) for grapheme in graphemes]


def remove_diacritics_from_grapheme(grapheme: str) -> str:
    decomposed = unicodedata.normalize("NFD", grapheme)
    stripped = "".join(char for char in decomposed if not unicodedata.category(char).startswith("M"))
    return unicodedata.normalize("NFC", stripped)


class OkpeToneRestorer:
    def __init__(self, artifact_dir: Path = ARTIFACT_DIR) -> None:
        self.artifact_dir = artifact_dir
        self.metadata = self._load_json("okpe_model_metadata.json")
        self.char2idx = self._load_pickle("okpe_grapheme_char2idx.pkl")
        self.idx2char = self._load_pickle("okpe_grapheme_idx2char.pkl")
        self.output_ids_by_base = self._index_output_ids_by_base()
        self.model = self._build_model()
        self.model.load_weights(self.artifact_dir / "okpe_bilstm_crf.weights.h5")

    def _load_json(self, name: str) -> dict[str, Any]:
        with open(self.artifact_dir / name, "r", encoding="utf-8") as handle:
            return json.load(handle)

    def _load_pickle(self, name: str) -> dict[Any, Any]:
        with open(self.artifact_dir / name, "rb") as handle:
            return pickle.load(handle)

    def _build_model(self) -> Model:
        vocab_size = int(self.metadata["vocab_size"])
        maxlen = int(self.metadata["maxlen"])
        embed_dim = int(self.metadata["embed_dim"])
        hidden_units = int(self.metadata["hidden_units"])
        dropout_rate = float(self.metadata["dropout_rate"])

        inputs = Input(shape=(maxlen,), name="input")
        x = Embedding(input_dim=vocab_size, output_dim=embed_dim, mask_zero=False, name="embedding")(inputs)
        x = Bidirectional(LSTM(hidden_units, return_sequences=True), name="bidirectional")(x)
        x = Dropout(dropout_rate, name="dropout")(x)
        x = Bidirectional(LSTM(hidden_units, return_sequences=True), name="bidirectional_1")(x)
        x = Dropout(dropout_rate, name="dropout_1")(x)
        x = TimeDistributed(Dense(128, activation="relu"), name="time_distributed")(x)
        outputs = TimeDistributed(Dense(vocab_size, activation="softmax"), name="time_distributed_1")(x)
        return Model(inputs=inputs, outputs=outputs, name="okpe_bilstm_tone_restorer")

    def _index_output_ids_by_base(self) -> dict[str, list[int]]:
        output_ids_by_base: dict[str, list[int]] = {}
        for idx, grapheme in self.idx2char.items():
            if not isinstance(grapheme, str) or grapheme.startswith("<"):
                continue
            base = remove_diacritics_from_grapheme(grapheme).lower()
            output_ids_by_base.setdefault(base, []).append(int(idx))
        return output_ids_by_base

    def _decode(self, predictions: np.ndarray, plain_graphemes: list[str]) -> str:
        restored: list[str] = []
        for position, grapheme in enumerate(plain_graphemes):
            base = grapheme.lower()
            allowed_ids = self.output_ids_by_base.get(base)
            if not allowed_ids:
                restored.append(grapheme)
                continue

            scores = predictions[position, allowed_ids]
            predicted = self.idx2char[allowed_ids[int(np.argmax(scores))]]
            if grapheme.isupper():
                predicted = predicted.upper()
            restored.append(predicted)
        return "".join(restored)

    def restore(self, text: str) -> dict[str, Any]:
        normalized = normalize_text(text)
        raw_graphemes = extract_graphemes(normalized)
        plain_graphemes = [remove_diacritics_from_grapheme(g) for g in raw_graphemes]
        model_graphemes = [grapheme.lower() for grapheme in plain_graphemes]

        unk_id = self.char2idx.get("<UNK>", 1)
        pad_id = self.char2idx.get("<PAD>", 0)
        sequence = [self.char2idx.get(grapheme, unk_id) for grapheme in model_graphemes]
        original_length = len(sequence)

        if original_length == 0:
            return {
                "input": text,
                "normalized_input": normalized,
                "restored": "",
                "grapheme_count": 0,
                "truncated": False,
            }

        maxlen = int(self.metadata["maxlen"])
        truncated = original_length > maxlen
        sequence = sequence[:maxlen]
        padded = pad_sequences([sequence], maxlen=maxlen, padding="post", truncating="post", value=pad_id)
        predictions = self.model.predict(padded, verbose=0)
        restored = self._decode(predictions[0][: len(sequence)], plain_graphemes[: len(sequence)])

        return {
            "input": text,
            "normalized_input": normalized,
            "restored": restored,
            "grapheme_count": original_length,
            "processed_grapheme_count": len(sequence),
            "truncated": truncated,
        }

    def info(self) -> dict[str, Any]:
        return {
            "model": "Okpe BiLSTM tone-mark restoration",
            "metadata": self.metadata,
            "vocab_size": len(self.char2idx),
            "artifacts": sorted(path.name for path in self.artifact_dir.iterdir()),
        }


@lru_cache(maxsize=1)
def get_restorer() -> OkpeToneRestorer:
    return OkpeToneRestorer()
