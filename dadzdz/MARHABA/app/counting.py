from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from math import hypot

from app.config import CountingLine


@dataclass(frozen=True)
class CrossingEvent:
    track_id: int
    direction: str
    point: tuple[float, float]
    frame_index: int


def signed_side(point: tuple[float, float], p1: tuple[int, int], p2: tuple[int, int]) -> float:
    return (p2[0] - p1[0]) * (point[1] - p1[1]) - (p2[1] - p1[1]) * (point[0] - p1[0])

def crosses_segment(old_point, new_point, p1, p2) -> bool:
    old_side = signed_side(old_point, p1, p2)
    new_side = signed_side(new_point, p1, p2)
    denominator = old_side - new_side
    if abs(denominator) < 1e-9:
        return False
    ratio = old_side / denominator
    if not 0 <= ratio <= 1:
        return False
    hit_x = old_point[0] + ratio * (new_point[0] - old_point[0])
    hit_y = old_point[1] + ratio * (new_point[1] - old_point[1])
    return min(p1[0], p2[0])-2 <= hit_x <= max(p1[0], p2[0])+2 and min(p1[1], p2[1])-2 <= hit_y <= max(p1[1], p2[1])+2


class LineCounter:
    """Counts a track only when its center crosses an oriented line."""

    def __init__(self, line: CountingLine) -> None:
        self.line = line
        self.previous: dict[int, tuple[float, tuple[float, float], int]] = {}
        self.age: dict[int, int] = defaultdict(int)
        self.last_event_frame: dict[int, int] = defaultdict(lambda: -10_000)
        self.entries = 0
        self.exits = 0

    def update(self, track_id: int, center: tuple[float, float], frame_index: int) -> CrossingEvent | None:
        current_side = signed_side(center, self.line.p1, self.line.p2)
        self.age[track_id] += 1
        previous = self.previous.get(track_id)
        self.previous[track_id] = (current_side, center, frame_index)
        if previous is None or self.age[track_id] < self.line.min_track_age:
            return None
        old_side, old_center, _ = previous
        if old_side == 0 or current_side == 0 or (old_side > 0) == (current_side > 0):
            return None
        if not crosses_segment(old_center, center, self.line.p1, self.line.p2):
            return None
        if frame_index - self.last_event_frame[track_id] < self.line.cooldown_frames:
            return None
        if hypot(center[0] - old_center[0], center[1] - old_center[1]) < 1.0:
            return None

        movement = "negative_to_positive" if old_side < 0 < current_side else "positive_to_negative"
        direction = "in" if movement == self.line.in_direction else "out"
        if direction == "in":
            self.entries += 1
        else:
            self.exits += 1
        self.last_event_frame[track_id] = frame_index
        return CrossingEvent(track_id=track_id, direction=direction, point=center, frame_index=frame_index)

    def prune(self, active_ids: set[int], max_missing_frames: int, frame_index: int) -> None:
        stale = [tid for tid, (_, _, seen) in self.previous.items() if tid not in active_ids and frame_index - seen > max_missing_frames]
        for track_id in stale:
            self.previous.pop(track_id, None)
            self.age.pop(track_id, None)
            self.last_event_frame.pop(track_id, None)


class DualLineCounter:
    def __init__(self, in_line: CountingLine, out_line: CountingLine, out_to_in: str = "in", in_to_out: str = "out") -> None:
        self.lines = {"in": LineCounter(in_line), "out": LineCounter(out_line)}
        self.last_line: dict[int, str] = {}
        self.out_to_in = out_to_in
        self.in_to_out = in_to_out

    def update(self, track_id: int, center: tuple[float, float], frame_index: int) -> str | None:
        crossed = [name for name, counter in self.lines.items() if counter.update(track_id, center, frame_index)]
        if not crossed:
            return None
        line = crossed[-1]
        previous = self.last_line.get(track_id)
        self.last_line[track_id] = line
        if previous == "out" and line == "in":
            return self.out_to_in
        if previous == "in" and line == "out":
            return self.in_to_out
        return None

    def prune(self, active_ids: set[int], max_missing_frames: int, frame_index: int) -> None:
        for counter in self.lines.values():
            counter.prune(active_ids, max_missing_frames, frame_index)
        self.last_line = {tid: line for tid, line in self.last_line.items() if tid in active_ids}