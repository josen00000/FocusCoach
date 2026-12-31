"""Raw state classification and flicker-resistant smoothing."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from focuscam.constants import STATES
from focuscam.types import Calibration, Observation


def _abs_delta(value: float | None, baseline: float | None) -> float | None:
    if value is None or baseline is None:
        return None
    return abs(value - baseline)


def eyes_are_closed(obs: Observation, threshold: float) -> bool:
    if obs.blink_score is None:
        return False
    return obs.blink_score >= threshold


def gaze_is_away(obs: Observation, calibration: Calibration, threshold: float) -> bool:
    if obs.gaze_x is None or obs.gaze_y is None:
        return False
    base_x = calibration.gaze_x if calibration.gaze_x is not None else 0.0
    base_y = calibration.gaze_y if calibration.gaze_y is not None else 0.0
    dx = obs.gaze_x - base_x
    dy = obs.gaze_y - base_y
    return (dx * dx + dy * dy) ** 0.5 >= threshold


def head_is_away(obs: Observation, calibration: Calibration, yaw_deg: float, pitch_deg: float) -> bool:
    yaw_delta = _abs_delta(obs.yaw, calibration.yaw if calibration.yaw is not None else 0.0)
    pitch_delta = _abs_delta(obs.pitch, calibration.pitch if calibration.pitch is not None else 0.0)
    if yaw_delta is not None and yaw_delta >= yaw_deg:
        return True
    if pitch_delta is not None and pitch_delta >= pitch_deg:
        return True
    return False


def classify_raw(
    obs: Observation,
    calibration: Calibration,
    cfg: dict[str, Any],
    eyes_closed_for: float,
) -> str:
    """Classify one observation before hold-time smoothing.

    Looking away while thinking is still logged as looking_away. Later labels
    teach the personal model which of those moments were real slips.
    """
    if not obs.camera_ok:
        return "unknown"
    if obs.phone_visible:
        return "phone_visible"
    if not obs.face_present and obs.person_present is False:
        return "away_from_desk"
    if not obs.face_present:
        # Face missing but a person is still in frame, or the person detector
        # has not reported yet: treat as looking away, not leaving the desk.
        return "looking_away"
    if eyes_are_closed(obs, float(cfg["eye_closed_threshold"])):
        if eyes_closed_for >= float(cfg["blink_ignore_seconds"]):
            return "eyes_closed"
        # Short blinks stay in the previous on-screen interpretation.
        if head_is_away(obs, calibration, float(cfg["yaw_away_deg"]), float(cfg["pitch_away_deg"])):
            return "looking_away"
        if gaze_is_away(obs, calibration, float(cfg["gaze_away_threshold"])):
            return "looking_away"
        return "focused_on_screen"
    if head_is_away(obs, calibration, float(cfg["yaw_away_deg"]), float(cfg["pitch_away_deg"])):
        return "looking_away"
    if gaze_is_away(obs, calibration, float(cfg["gaze_away_threshold"])):
        return "looking_away"
    if obs.yaw is None and obs.pitch is None and obs.gaze_x is None:
        return "unknown"
    return "focused_on_screen"


@dataclass
class TimelineSegment:
    start_t: float
    end_t: float
    state: str


class StateSmoother:
    """Hold a candidate state for a few seconds before switching."""

    def __init__(self, cfg: dict[str, Any]):
        self.cfg = cfg
        self.current = "unknown"
        self.candidate: str | None = None
        self.candidate_since: float | None = None
        self.eyes_closed_since: float | None = None
        self.segment_start: float | None = None
        self.segments: list[TimelineSegment] = []
        self.last_t: float | None = None

    def _hold_for(self, state: str) -> float:
        if state == "away_from_desk":
            return float(self.cfg["away_hold_seconds"])
        return float(self.cfg["state_hold_seconds"])

    def _close_segment(self, end_t: float) -> None:
        if self.segment_start is None:
            self.segment_start = end_t
            return
        if end_t > self.segment_start:
            self.segments.append(TimelineSegment(self.segment_start, end_t, self.current))
        self.segment_start = end_t

    def update(self, obs: Observation, calibration: Calibration) -> str:
        t = obs.t
        if self.segment_start is None:
            self.segment_start = t
        if eyes_are_closed(obs, float(self.cfg["eye_closed_threshold"])) and obs.face_present:
            if self.eyes_closed_since is None:
                self.eyes_closed_since = t
            closed_for = t - self.eyes_closed_since
        else:
            self.eyes_closed_since = None
            closed_for = 0.0

        raw = classify_raw(obs, calibration, self.cfg, closed_for)
        if raw not in STATES:
            raw = "unknown"

        if raw == self.current:
            self.candidate = None
            self.candidate_since = None
            self.last_t = t
            return self.current

        if self.candidate != raw:
            self.candidate = raw
            self.candidate_since = t
            self.last_t = t
            return self.current

        assert self.candidate_since is not None
        if t - self.candidate_since >= self._hold_for(raw):
            self._close_segment(t)
            self.current = raw
            self.candidate = None
            self.candidate_since = None
        self.last_t = t
        return self.current

    def finish(self, end_t: float | None = None) -> list[TimelineSegment]:
        t = end_t if end_t is not None else self.last_t
        if t is None:
            return list(self.segments)
        self._close_segment(t)
        return list(self.segments)


def seconds_in_states(
    segments: list[TimelineSegment],
    window_start: float,
    window_end: float,
) -> dict[str, float] | None:
    if window_end <= window_start:
        return None
    totals = {state: 0.0 for state in STATES}
    covered = 0.0
    for segment in segments:
        start = max(segment.start_t, window_start)
        end = min(segment.end_t, window_end)
        if end > start:
            totals[segment.state] += end - start
            covered += end - start
    if covered <= 0:
        return None
    return totals
