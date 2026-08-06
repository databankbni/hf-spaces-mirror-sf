from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field


Point = tuple[int, int]


class CountingLine(BaseModel):
    name: str = "main"
    p1: Point
    p2: Point
    in_direction: Literal["negative_to_positive", "positive_to_negative"] = "negative_to_positive"
    min_track_age: int = Field(default=3, ge=1)
    cooldown_frames: int = Field(default=20, ge=0)


class CameraConfig(BaseModel):
    id: str
    name: str
    zone: Literal["A", "B", "C"]
    source: str
    enabled: bool = True
    line: CountingLine
    roi: list[Point] | None = None


class ModelConfig(BaseModel):
    weights: str = "yolo26s.pt"
    tracker: str = "bytetrack.yaml"
    confidence: float = Field(default=0.25, ge=0, le=1)
    iou: float = Field(default=0.7, ge=0, le=1)
    image_size: int = 960
    device: str = "0"
    inference_fps: float = 10.0
    vehicle_classes: list[int] = [2, 3, 5, 7]


class AppConfig(BaseModel):
    model: ModelConfig = ModelConfig()
    cameras: list[CameraConfig]
    initial_occupancy: dict[str, int] = {"A": 0, "B": 0, "C": 0}


def _expand(value: object) -> object:
    if isinstance(value, str):
        return os.path.expandvars(value)
    if isinstance(value, list):
        return [_expand(item) for item in value]
    if isinstance(value, dict):
        return {key: _expand(item) for key, item in value.items()}
    return value


def load_config(path: str | Path | None = None) -> AppConfig:
    config_path = Path(path or os.getenv("MARHABA_CONFIG", "config.yaml"))
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    return AppConfig.model_validate(_expand(raw))
