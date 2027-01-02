"""Detector observations for data collection."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


def none_if_missing(value: Any) -> Any:
    """Keep missing numeric readings as None. Never coerce them to 0."""
    return value


@dataclass
class Observation:
    """One sampled moment from the detectors.

    Angles are raw degrees. Gaze is a unitless offset. A missing measurement
    is None, never 0.
    """

    t: float
    camera_ok: bool = True
    face_present: bool = False
    person_present: bool | None = None
    phone_visible: bool | None = None
    yaw: float | None = None
    pitch: float | None = None
    roll: float | None = None
    gaze_x: float | None = None
    gaze_y: float | None = None
    blink_score: float | None = None
    mouth_open: float | None = None
    smile: float | None = None
    brow_raise: float | None = None
    brow_furrow: float | None = None
    pose_lean: float | None = None
    shoulder_x: float | None = None
    shoulder_y: float | None = None
    hand_near_face: bool | None = None
    hand_activity: float | None = None
    motion_energy: float | None = None
    extras: dict[str, Any] = field(default_factory=dict)


@dataclass
class Calibration:
    """Unused by the live collector. Kept so leftover calibration helpers still import."""

    yaw: float | None = None
    pitch: float | None = None
    roll: float | None = None
    gaze_x: float | None = None
    gaze_y: float | None = None
    calibrated_at: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "yaw": self.yaw,
            "pitch": self.pitch,
            "roll": self.roll,
            "gaze_x": self.gaze_x,
            "gaze_y": self.gaze_y,
            "calibrated_at": self.calibrated_at,
        }

    @property
    def has_angles(self) -> bool:
        return self.yaw is not None and self.pitch is not None
