from __future__ import annotations

import logging
import threading
import time
from collections import Counter
from typing import Any

import cv2
from ultralytics import YOLO

from app.config import AppConfig, CameraConfig
from app.counting import DualLineCounter
from app.state import StateStore


LOGGER = logging.getLogger("marhaba.engine")
COCO_VEHICLES = {2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}
ENGINE_BUILD = "clean-no-roi-v3"


class CameraProcessor:
    """Runs detection, tracking and dual-line counting for one camera."""

    def __init__(self, camera: CameraConfig, config: AppConfig, store: StateStore) -> None:
        self.camera = camera
        self.config = config
        self.store = store
        self.model: YOLO | None = None

        initial_line = camera.line.model_copy(deep=True)
        self.counter = DualLineCounter(
            initial_line.model_copy(deep=True),
            initial_line.model_copy(deep=True),
        )
        self.line_percent: dict[str, dict[str, float]] | None = None

        self.entries = 0
        self.exits = 0
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None
        self.latest_jpeg: bytes | None = None
        self.jpeg_lock = threading.Lock()
        self.line_lock = threading.Lock()

    def set_line_percent(
        self,
        values: dict[str, dict[str, float]],
        out_to_in: str = "in",
        in_to_out: str = "out",
    ) -> None:
        """Apply line coordinates received from the dashboard.

        Coordinates are percentages of the source frame. Reconfiguring a camera
        resets its counters so old and new counting geometries are not mixed.
        """
        clean_values = {
            name: {
                "x1": max(0.0, min(100.0, float(values[name]["x1"]))),
                "x2": max(0.0, min(100.0, float(values[name]["x2"]))),
                "y": max(0.0, min(100.0, float(values[name]["y"]))),
            }
            for name in ("in", "out")
        }
        with self.line_lock:
            self.line_percent = clean_values
            self.counter = DualLineCounter(
                self.counter.lines["in"].line.model_copy(deep=True),
                self.counter.lines["out"].line.model_copy(deep=True),
                out_to_in=out_to_in,
                in_to_out=in_to_out,
            )
            self.entries = 0
            self.exits = 0

    def start(self) -> None:
        if self.thread and self.thread.is_alive():
            return
        self.stop_event.clear()
        self.thread = threading.Thread(
            target=self._run,
            name=f"camera-{self.camera.id}",
            daemon=True,
        )
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=5)

    def _apply_line_coordinates(self, frame_width: int, frame_height: int) -> None:
        with self.line_lock:
            if not self.line_percent:
                return
            for name, line_counter in self.counter.lines.items():
                values = self.line_percent[name]
                line_counter.line.p1 = (
                    round(frame_width * values["x1"] / 100),
                    round(frame_height * values["y"] / 100),
                )
                line_counter.line.p2 = (
                    round(frame_width * values["x2"] / 100),
                    round(frame_height * values["y"] / 100),
                )

    def _publish_frame(self, frame, results: Any) -> None:
        # Render only YOLO vehicle boxes on a clean copy of the source frame.
        # No ROI, legacy green line or counting line is drawn in the backend.
        annotated = results.plot(
            img=frame.copy(),
            boxes=True,
            labels=True,
            masks=False,
            probs=False,
        )
        encoded, jpeg = cv2.imencode(
            ".jpg",
            annotated,
            [cv2.IMWRITE_JPEG_QUALITY, 78],
        )
        if encoded:
            with self.jpeg_lock:
                self.latest_jpeg = jpeg.tobytes()

    def _run(self) -> None:
        model_config = self.config.model
        self.model = YOLO(model_config.weights)
        frame_index = 0
        failures = 0

        while not self.stop_event.is_set():
            capture = cv2.VideoCapture(self.camera.source)
            if not capture.isOpened():
                failures += 1
                self.store.update_camera(
                    self.camera.id,
                    {
                        "status": "offline",
                        "error": "source_unavailable",
                        "failures": failures,
                    },
                )
                self.stop_event.wait(min(30, 2 ** min(failures, 5)))
                continue

            failures = 0
            source_fps = capture.get(cv2.CAP_PROP_FPS) or 25.0
            process_every = max(1, round(source_fps / model_config.inference_fps))
            metric_started = time.perf_counter()
            processed_frames = 0

            while not self.stop_event.is_set():
                ok, frame = capture.read()
                if not ok:
                    break

                frame_index += 1
                if frame_index % process_every:
                    continue

                frame_height, frame_width = frame.shape[:2]
                self._apply_line_coordinates(frame_width, frame_height)
                inference_started = time.perf_counter()

                results = self.model.track(
                    frame,
                    persist=True,
                    tracker=model_config.tracker,
                    conf=model_config.confidence,
                    iou=model_config.iou,
                    imgsz=model_config.image_size,
                    classes=model_config.vehicle_classes,
                    device=model_config.device,
                    verbose=False,
                )[0]

                active_ids: set[int] = set()
                class_counts: Counter[str] = Counter()
                boxes = results.boxes

                if boxes is not None and boxes.id is not None:
                    track_ids = boxes.id.int().cpu().tolist()
                    class_ids = boxes.cls.int().cpu().tolist()
                    coordinates = boxes.xyxy.cpu().tolist()
                    confidences = boxes.conf.cpu().tolist()

                    for track_id, class_id, box, confidence in zip(
                        track_ids,
                        class_ids,
                        coordinates,
                        confidences,
                    ):
                        active_ids.add(track_id)
                        vehicle_type = COCO_VEHICLES.get(class_id, str(class_id))
                        class_counts[vehicle_type] += 1

                        x1, _y1, x2, y2 = box
                        tracking_point = ((x1 + x2) / 2.0, y2)
                        direction = self.counter.update(track_id, tracking_point, frame_index)
                        if not direction:
                            continue

                        if direction == "in":
                            self.entries += 1
                        else:
                            self.exits += 1

                        self.store.register_crossing(
                            self.camera.id,
                            self.camera.zone,
                            {
                                "track_id": track_id,
                                "direction": direction,
                                "vehicle_type": vehicle_type,
                                "confidence": round(float(confidence), 3),
                            },
                        )

                self.counter.prune(
                    active_ids,
                    max_missing_frames=150,
                    frame_index=frame_index,
                )
                self._publish_frame(frame, results)

                processed_frames += 1
                metric_elapsed = max(time.perf_counter() - metric_started, 1e-6)
                self.store.update_camera(
                    self.camera.id,
                    {
                        "status": "online",
                        "name": self.camera.name,
                        "zone": self.camera.zone,
                        "fps": round(processed_frames / metric_elapsed, 1),
                        "latency_ms": round(
                            (time.perf_counter() - inference_started) * 1000,
                            1,
                        ),
                        "objects": sum(class_counts.values()),
                        "classes": dict(class_counts),
                        "entries": self.entries,
                        "exits": self.exits,
                    },
                )

                if metric_elapsed >= 5:
                    processed_frames = 0
                    metric_started = time.perf_counter()

            capture.release()
            self.store.update_camera(
                self.camera.id,
                {
                    "status": "reconnecting",
                    "name": self.camera.name,
                    "zone": self.camera.zone,
                },
            )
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
        YOLO(self.config.model.weights)
        self.store.set_model(self.config.model.weights, self.config.model.tracker)

        for camera in self.config.cameras:
            if not camera.enabled:
                continue
            processor = CameraProcessor(camera, self.config, self.store)
            self.processors[camera.id] = processor
            processor.start()

    def stop(self) -> None:
        for processor in self.processors.values():
            processor.stop()

    def get_jpeg(self, camera_id: str) -> bytes | None:
        processor = self.processors.get(camera_id)
        return processor.jpeg() if processor else None