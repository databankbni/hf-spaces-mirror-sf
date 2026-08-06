import json
import os
from dataclasses import dataclass
from enum import Enum

from src.display.formatting import model_hyperlink


class ModelType(Enum):
    PT = ("🟢", "pretrained")
    ZT = ("🔴", "zero-shot")
    FT = ("🟣", "fine-tuned")
    AG = ("🟡", "agentic")
    DL = ("🔷", "deep-learning")
    ST = ("🔶", "statistical")
    Unknown = ("?", "")

    def __init__(self, symbol: str, label: str):
        self.symbol = symbol
        self.label = label

    @staticmethod
    def from_str(model_type: str) -> "ModelType":
        mapping = {
            "fine-tuned": ModelType.FT,
            "pretrained": ModelType.PT,
            "zero-shot": ModelType.ZT,
            "agentic": ModelType.AG,
            "deep-learning": ModelType.DL,
            "statistical": ModelType.ST,
        }
        return mapping.get(model_type, ModelType.Unknown)


@dataclass
class ModelConfig:
    model: str
    model_link: str = ""
    model_type: ModelType = ModelType.Unknown
    code_link: str = ""
    precision: str = "?"
    org: str = ""
    testdata_leakage: str = "N/A"
    replication_code_available: str = "N/A"

    @classmethod
    def init_from_json_file(cls, json_filepath: str) -> "ModelConfig":
        with open(json_filepath) as fp:
            data = json.load(fp)
        return cls(
            model=data.get("model", ""),
            model_link=data.get("model_link", ""),
            model_type=ModelType.from_str(data.get("model_type", "")),
            code_link=data.get("code_link", ""),
            precision=data.get("model_dtype", "?"),
            org=data.get("org", ""),
            testdata_leakage=data.get("testdata_leakage", "N/A"),
            replication_code_available=data.get("replication_code_available", "N/A"),
        )

    def to_dict(self) -> dict:
        return {
            "model": self.model,
            "model_w_link": model_hyperlink(self.model_link, self.code_link, self.model),
            "Precision": self.precision,
            "Type": self.model_type.label,
            "T": self.model_type.symbol,
            "Organization": self.org,
            "Test Leak.": self.testdata_leakage,
            "Replication Code": self.replication_code_available,
        }


def get_model_info(results_path: str) -> list[ModelConfig]:
    model_infos: dict[str, ModelConfig] = {}
    for root, _, files in os.walk(results_path):
        for file in files:
            if file != "config.json":
                continue
            model_info = ModelConfig.init_from_json_file(os.path.join(root, file))
            model_infos[model_info.model] = model_info
    return list(model_infos.values())
