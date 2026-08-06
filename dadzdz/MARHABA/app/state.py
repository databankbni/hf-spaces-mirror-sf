from __future__ import annotations

from copy import deepcopy
from datetime import UTC, datetime
from threading import RLock


class StateStore:
    def __init__(self, initial_occupancy: dict[str, int], on_crossing=None) -> None:
        self._lock = RLock()
        self._on_crossing = on_crossing
        self._state = {
            "timestamp": datetime.now(UTC).isoformat(),
            "model": {"name": "yolo26s.pt", "tracker": "ByteTrack", "mode": "pretrained"},
            "zones": {zone: {"count": count, "entries": 0, "exits": 0} for zone, count in initial_occupancy.items()},
            "cameras": {},
            "events": [],
        }

    def set_model(self, name: str, tracker: str) -> None:
        with self._lock:
            self._state["model"] = {"name": name, "tracker": tracker, "mode": "pretrained"}

    def update_camera(self, camera_id: str, payload: dict) -> None:
        with self._lock:
            self._state["timestamp"] = datetime.now(UTC).isoformat()
            self._state["cameras"][camera_id] = payload

    def register_crossing(self, camera_id: str, zone: str, event: dict) -> None:
        with self._lock:
            metrics = self._state["zones"][zone]
            if event["direction"] == "in":
                metrics["entries"] += 1
                metrics["count"] += 1
            else:
                metrics["exits"] += 1
                metrics["count"] = max(0, metrics["count"] - 1)
            item = {"camera_id": camera_id, "zone": zone, "timestamp": datetime.now(UTC).isoformat(), **event}
            self._state["events"].insert(0, item)
            del self._state["events"][100:]
            if self._on_crossing:
                self._on_crossing(zone, event["direction"], event.get("vehicle_type", "unknown"), item["timestamp"])

    def snapshot(self) -> dict:
        with self._lock:
            return deepcopy(self._state)
