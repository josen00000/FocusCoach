"""Raw 10-second feature windows for later personal-model training."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from focuscam.types import Observation


FEATURE_KEYS = (
    "face_present_fraction",
    "yaw_mean",
    "pitch_mean",
    "roll_mean",
    "gaze_x_mean",
    "gaze_y_mean",
    "blink_count",
    "mouth_open_mean",
    "smile_mean",
    "brow_raise_mean",
    "brow_furrow_mean",
    "pose_lean_mean",
    "shoulder_movement",
    "hand_near_face_fraction",
    "hand_activity_mean",
    "motion_energy_mean",
    "phone_detection_count",
    "person_present_fraction",
)


def _mean(values: list[float]) -> float | None:
    if not values:
        return None
    return sum(values) / len(values)


def missing_feature_window(start: str, end: str, window_seconds: int) -> dict[str, Any]:
    row = {
        "start": start,
        "end": end,
        "window_seconds": window_seconds,
    }
    for key in FEATURE_KEYS:
        row[key] = None
    return row


class WindowTracker:
    def __init__(self, window_seconds: int = 10):
        self.window_seconds = int(window_seconds)
        self.samples: list[Observation] = []
        self.next_close = float(self.window_seconds)
        self.origin_t: float | None = None

    def add(self, obs: Observation) -> None:
        if self.origin_t is None:
            self.origin_t = obs.t
        self.samples.append(obs)

    def collect_ready(self, now_t: float, iso_for, force: bool = False) -> list[dict[str, Any]]:
        if self.origin_t is None:
            return []
        elapsed = now_t - self.origin_t
        windows: list[dict[str, Any]] = []
        size = self.window_seconds
        while self.next_close <= elapsed or (force and self.next_close - size < elapsed):
            end_rel = self.next_close if not force else min(self.next_close, elapsed)
            start_rel = end_rel - size
            if force and end_rel - start_rel < size and self.next_close > elapsed:
                start_rel = max(0.0, self.next_close - size)
                end_rel = elapsed
                if end_rel <= start_rel:
                    break
            start_t = self.origin_t + start_rel
            end_t = self.origin_t + end_rel
            windows.append(self._features_for(start_t, end_t, size, iso_for))
            if force and self.next_close > elapsed:
                self.next_close = elapsed + size
                break
            self.next_close += size
        return windows

    def _features_for(self, start_t: float, end_t: float, size: int, iso_for) -> dict[str, Any]:
        start_iso = iso_for(start_t)
        end_iso = iso_for(end_t)
        samples = [sample for sample in self.samples if start_t <= sample.t <= end_t]
        if not samples:
            return missing_feature_window(start_iso, end_iso, size)

        face_flags = [1.0 if sample.face_present else 0.0 for sample in samples]
        person_flags = [1.0 if sample.person_present else 0.0 for sample in samples if sample.person_present is not None]
        yaw = [sample.yaw for sample in samples if sample.yaw is not None]
        pitch = [sample.pitch for sample in samples if sample.pitch is not None]
        roll = [sample.roll for sample in samples if sample.roll is not None]
        gaze_x = [sample.gaze_x for sample in samples if sample.gaze_x is not None]
        gaze_y = [sample.gaze_y for sample in samples if sample.gaze_y is not None]
        mouth = [sample.mouth_open for sample in samples if sample.mouth_open is not None]
        smile = [sample.smile for sample in samples if sample.smile is not None]
        brow_raise = [sample.brow_raise for sample in samples if sample.brow_raise is not None]
        brow_furrow = [sample.brow_furrow for sample in samples if sample.brow_furrow is not None]
        lean = [sample.pose_lean for sample in samples if sample.pose_lean is not None]
        motion = [sample.motion_energy for sample in samples if sample.motion_energy is not None]
        hand_near = [1.0 if sample.hand_near_face else 0.0 for sample in samples if sample.hand_near_face is not None]
        hand_activity = [sample.hand_activity for sample in samples if sample.hand_activity is not None]

        blink_count = 0
        prev_blink = False
        phone_count = 0
        shoulder_moves: list[float] = []
        prev_shoulder: tuple[float, float] | None = None
        face_seen = any(sample.face_present for sample in samples)
        for sample in samples:
            blinking = sample.blink_score is not None and sample.blink_score >= 0.5
            if blinking and not prev_blink:
                blink_count += 1
            prev_blink = blinking
            if sample.phone_visible:
                phone_count += 1
            if sample.shoulder_x is not None and sample.shoulder_y is not None:
                if prev_shoulder is not None:
                    dx = sample.shoulder_x - prev_shoulder[0]
                    dy = sample.shoulder_y - prev_shoulder[1]
                    shoulder_moves.append((dx * dx + dy * dy) ** 0.5)
                prev_shoulder = (sample.shoulder_x, sample.shoulder_y)

        return {
            "start": start_iso,
            "end": end_iso,
            "window_seconds": size,
            "face_present_fraction": _mean(face_flags),
            "yaw_mean": _mean(yaw),
            "pitch_mean": _mean(pitch),
            "roll_mean": _mean(roll),
            "gaze_x_mean": _mean(gaze_x),
            "gaze_y_mean": _mean(gaze_y),
            "blink_count": blink_count if face_seen else None,
            "mouth_open_mean": _mean(mouth),
            "smile_mean": _mean(smile),
            "brow_raise_mean": _mean(brow_raise),
            "brow_furrow_mean": _mean(brow_furrow),
            "pose_lean_mean": _mean(lean),
            "shoulder_movement": _mean(shoulder_moves),
            "hand_near_face_fraction": _mean(hand_near),
            "hand_activity_mean": _mean(hand_activity),
            "motion_energy_mean": _mean(motion),
            "phone_detection_count": phone_count,
            "person_present_fraction": _mean(person_flags),
        }


def session_data_dir(data_root: str | Path, when) -> Path:
    return Path(data_root) / when.strftime("%Y-%m-%d")


def features_path(data_root: str | Path, when, session_id: str) -> Path:
    return session_data_dir(data_root, when) / f"{session_id}.features.jsonl"


def aw_path(data_root: str | Path, when, session_id: str) -> Path:
    return session_data_dir(data_root, when) / f"{session_id}.aw.json"


def write_features_jsonl(path: str | Path, windows: list[dict[str, Any]]) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        for window in windows:
            handle.write(json.dumps(window, ensure_ascii=False))
            handle.write("\n")
    return target
