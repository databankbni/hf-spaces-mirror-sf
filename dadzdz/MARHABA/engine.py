from __future__ import annotations

import logging
import threading
import time
from collections import Counter

import cv2
import numpy as np
from ultralytics import YOLO

from app.config import AppConfig, CameraConfig
from app.counting import LineCounter
from app.state import StateStore


LOGGER = logging.getLogger("marhaba.engine")
COCO_VEHICLES = {2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}


class CameraProcessor:
    def __init__(self, camera: CameraConfig, config: AppConfig, store: StateStore) -> None:
        self.camera = camera
        self.config = config
        self.model: YOLO | None = None
        self.store = store
        self.counter = LineCounter(camera.line)
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None
        self.latest_jpeg: bytes | None = None
        self.jpeg_lock = threading.Lock()

    def start(self) -> None:
        if self.thread and self.thread.is_alive():
            return
        self.stop_event.clear()
        self.thread = threading.Thread(target=self._run, name=f"camera-{self.camera.id}", daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()

    def _run(self) -> None:
        model_cfg = self.config.model
        # Each source owns its tracker state. A shared Ultralytics predictor would
        # mix persistent track IDs between cameras and is not thread-safe.
        self.model = YOLO(model_cfg.weights)
        frame_index = 0
        failures = 0
        while not self.stop_event.is_set():
            capture = cv2.VideoCapture(self.camera.source)
            if not capture.isOpened():
                failures += 1
                self.store.update_camera(self.camera.id, {"status": "offline", "error": "source_unavailable", "failures": failures})
                self.stop_event.wait(min(30, 2**min(failures, 5)))
                continue
            failures = 0
            source_fps = capture.get(cv2.CAP_PROP_FPS) or 25.0
            process_every = max(1, round(source_fps / model_cfg.inference_fps))
            last_time = time.perf_counter()
            processed = 0
            while not self.stop_event.is_set():
                ok, frame = capture.read()
                if not ok:
                    break
                frame_index += 1
                if frame_index % process_every:
                    continue
                started = time.perf_counter()
                results = self.model.track(
                    frame,
                    persist=True,
                    tracker=model_cfg.tracker,
                    conf=model_cfg.confidence,
                    iou=model_cfg.iou,
                    imgsz=model_cfg.image_size,
                    classes=model_cfg.vehicle_classes,
                    device=model_cfg.device,
                    verbose=False,
                )[0]
                active_ids: set[int] = set()
                class_counts: Counter[str] = Counter()
                if results.boxes is not None and results.boxes.id is not None:
                    ids = results.boxes.id.int().cpu().tolist()
                    classes = results.boxes.cls.int().cpu().tolist()
                    boxes = results.boxes.xyxy.cpu().tolist()
                    confidences = results.boxes.conf.cpu().tolist()
                    for track_id, cls, box, confidence in zip(ids, classes, boxes, confidences):
                        active_ids.add(track_id)
                        class_counts[COCO_VEHICLES.get(cls, str(cls))] += 1
                        x1, y1, x2, y2 = box
                        center = ((x1 + x2) / 2.0, y2)
                        crossing = self.counter.update(track_id, center, frame_index)
                        if crossing:
                            self.store.register_crossing(self.camera.id, self.camera.zone, {
                                "track_id": crossing.track_id,
                                "direction": crossing.direction,
                                "vehicle_type": COCO_VEHICLES.get(cls, str(cls)),
                                "confidence": round(float(confidence), 3),
                            })
                self.counter.prune(active_ids, max_missing_frames=150, frame_index=frame_index)
                annotated = results.plot()
                cv2.line(annotated, self.camera.line.p1, self.camera.line.p2, (52, 213, 164), 3)
                if self.camera.roi:
                    cv2.polylines(annotated, [np.array(self.camera.roi, dtype=np.int32)], True, (75, 167, 255), 2)
                encoded, jpeg = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 78])
                if encoded:
                    with self.jpeg_lock:
                        self.latest_jpeg = jpeg.tobytes()
                processed += 1
                elapsed = max(time.perf_counter() - last_time, 1e-6)
                self.store.update_camera(self.camera.id, {
                    "status": "online",
                    "name": self.camera.name,
                    "zone": self.camera.zone,
                    "fps": round(processed / elapsed, 1),
                    "latency_ms": round((time.perf_counter() - started) * 1000, 1),
                    "objects": sum(class_counts.values()),
                    "classes": dict(class_counts),
                    "entries": self.counter.entries,
                    "exits": self.counter.exits,
                })
                if elapsed >= 5:
                    processed = 0
                    last_time = time.perf_counter()
            capture.release()
            self.store.update_camera(self.camera.id, {"status": "reconnecting", "name": self.camera.name, "zone": self.camera.zone})
            self.stop_event.wait(1)

    def jpeg(self) -> bytes | None:
        with self.jpeg_lock:
            return self.latest_jpeg


class VisionEngine:
    def __init__(self, config: AppConfig, store: StateStore) -> None:
        self.config = config
        self.store = store
        self.processors: dict[str, CameraProcessor] = {}

    def start(self) -> None:
        LOGGER.info("Loading pretrained model %s", self.config.model.weights)
        # Warm the model cache once; processors then create isolated predictors.
        YOLO(self.config.model.weights)
        self.store.set_model(self.config.model.weights, self.config.model.tracker)
        for camera in self.config.cameras:
            if camera.enabled:
                processor = CameraProcessor(camera, self.config, self.store)
                self.processors[camera.id] = processor
                processor.start()

    def stop(self) -> None:
        for processor in self.processors.values():
            processor.stop()

    def get_jpeg(self, camera_id: str) -> bytes | None:
        processor = self.processors.get(camera_id)
        return processor.jpeg() if processor else None
