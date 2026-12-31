"""Session-start calibration: save personal baseline angles only."""

from __future__ import annotations

from statistics import median

from focuscam.timeutil import to_iso
from focuscam.types import Calibration, Observation


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    return float(median(values))


class Calibrator:
    def __init__(self, duration_seconds: float, tz_name: str):
        self.duration_seconds = duration_seconds
        self.tz_name = tz_name
        self.started_t: float | None = None
        self.yaw: list[float] = []
        self.pitch: list[float] = []
        self.roll: list[float] = []
        self.gaze_x: list[float] = []
        self.gaze_y: list[float] = []

    def start(self, t: float) -> None:
        self.started_t = t

    def add(self, obs: Observation) -> None:
        if not obs.face_present:
            return
        if obs.yaw is not None:
            self.yaw.append(obs.yaw)
        if obs.pitch is not None:
            self.pitch.append(obs.pitch)
        if obs.roll is not None:
            self.roll.append(obs.roll)
        if obs.gaze_x is not None:
            self.gaze_x.append(obs.gaze_x)
        if obs.gaze_y is not None:
            self.gaze_y.append(obs.gaze_y)

    def done(self, t: float) -> bool:
        if self.started_t is None:
            return False
        return (t - self.started_t) >= self.duration_seconds

    def result(self, calibrated_at) -> Calibration:
        return Calibration(
            yaw=_median(self.yaw),
            pitch=_median(self.pitch),
            roll=_median(self.roll),
            gaze_x=_median(self.gaze_x),
            gaze_y=_median(self.gaze_y),
            calibrated_at=to_iso(calibrated_at, self.tz_name),
        )
