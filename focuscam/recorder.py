"""Turn a stream of observations into presence, labels, and raw features."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from focuscam.features import WindowTracker
from focuscam.labels import DebouncedPress
from focuscam.states import PresenceSmoother, TimelineSegment
from focuscam.timeutil import add_seconds, parse_iso, to_iso
from focuscam.types import Observation


class SessionRecorder:
    def __init__(
        self,
        cfg: dict[str, Any],
        session_id: str,
        started_at: datetime,
    ):
        self.cfg = cfg
        self.tz_name = cfg.get("timezone", "America/Chicago")
        self.session_id = session_id
        self.started_at = started_at
        self.smoother = PresenceSmoother(cfg)
        self.windows = WindowTracker(int(cfg.get("feature_window_seconds", 10)))
        debounce = float(cfg.get("label_debounce_seconds", 3))
        self.slipped = DebouncedPress(debounce)
        self.back_to_focus = DebouncedPress(debounce)
        self.origin_t: float | None = 0.0
        self.window_rows: list[dict[str, Any]] = []
        self.labels: list[dict[str, Any]] = []
        self.camera_errors: list[dict[str, Any]] = []
        self.last_state = "present"
        self.last_t: float | None = None
        self.video: dict[str, Any] | None = None
        self.video_start_t: float | None = None
        self.phone_events: list[dict[str, Any]] = []
        self.add_label(0.0, "focus_start", source="session_start", debounce=False)

    def iso_for(self, t: float) -> str:
        if self.origin_t is None:
            return to_iso(self.started_at, self.tz_name)
        return to_iso(add_seconds(self.started_at, t - self.origin_t), self.tz_name)

    def add_camera_error(self, t: float, message: str) -> None:
        self.camera_errors.append({"at": self.iso_for(t), "message": message})

    def set_video(self, video: dict[str, Any] | None, start_t: float | None = None) -> None:
        self.video = video
        if start_t is not None:
            self.video_start_t = start_t

    def video_offset_seconds(self, t: float) -> float:
        origin = self.video_start_t if self.video_start_t is not None else (self.origin_t or 0.0)
        return max(0.0, float(t) - float(origin))

    def add_label(
        self,
        t: float,
        label_type: str,
        source: str = "hotkey",
        debounce: bool = True,
        timestamp: str | None = None,
    ) -> dict[str, Any] | None:
        if debounce:
            marker = self.back_to_focus if label_type == "back_to_focus" else self.slipped
            if label_type == "focus_start":
                return None
            if not marker.accept(t):
                return None
        offset_t = t
        if timestamp:
            try:
                marked_at = parse_iso(timestamp)
                offset_t = max(0.0, (marked_at - self.started_at).total_seconds())
            except ValueError:
                offset_t = t
        label = {
            "type": label_type,
            "t": timestamp or self.iso_for(t),
            "video_offset_seconds": round(self.video_offset_seconds(offset_t), 3),
            "source": source,
        }
        self.labels.append(label)
        return label

    def add_observation(self, obs: Observation) -> str:
        if not obs.camera_ok:
            self.add_camera_error(obs.t, "camera frame missing or unreadable")
        if obs.phone_visible:
            self.phone_events.append({"t": self.iso_for(obs.t), "phone_visible": True})
        state = self.smoother.update(obs)
        self.windows.add(obs)
        self.window_rows.extend(self.windows.collect_ready(obs.t, self.iso_for))
        self.last_state = state
        self.last_t = obs.t
        return state

    def finish(self, ended_at: datetime, end_t: float | None = None) -> dict[str, Any]:
        t = end_t if end_t is not None else self.last_t
        if t is None:
            t = 0.0
            if self.origin_t is None:
                self.origin_t = 0.0
        segments = self.smoother.finish(t)
        self.window_rows.extend(self.windows.collect_ready(t, self.iso_for, force=True))
        presence = [
            {
                "start": self.iso_for(segment.start_t),
                "end": self.iso_for(segment.end_t),
                "state": segment.state,
            }
            for segment in segments
        ]
        return {
            "session_id": self.session_id,
            "started_at": to_iso(self.started_at, self.tz_name),
            "ended_at": to_iso(ended_at, self.tz_name),
            "video": self.video,
            "presence": presence,
            "labels": self.labels,
            "distracting_app_spans": [],
            "aw_status": "skipped",
            "camera_errors": self.camera_errors,
        }


def replay_observations(
    cfg: dict[str, Any],
    observations: list[Observation],
    session_id: str,
    started_at: datetime,
    calibration: Any = None,
) -> dict[str, Any]:
    del calibration
    recorder = SessionRecorder(cfg, session_id, started_at)
    for obs in observations:
        recorder.add_observation(obs)
    ended = add_seconds(started_at, (observations[-1].t - observations[0].t) if observations else 0.0)
    session = recorder.finish(ended, observations[-1].t if observations else 0.0)
    session["labels"] = recorder.labels
    return session
