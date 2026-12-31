"""Turn a stream of observations into one focus-vision session record."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Callable

from focuscam.clips import ClipJob, ClipPlanner
from focuscam.features import WindowTracker
from focuscam.states import StateSmoother, TimelineSegment
from focuscam.timeutil import add_seconds, to_iso
from focuscam.types import Calibration, Observation


class SessionRecorder:
    def __init__(
        self,
        cfg: dict[str, Any],
        session_id: str,
        started_at: datetime,
        calibration: Calibration | None = None,
    ):
        self.cfg = cfg
        self.tz_name = cfg.get("timezone", "America/Chicago")
        self.session_id = session_id
        self.started_at = started_at
        self.calibration = calibration or Calibration()
        self.smoother = StateSmoother(cfg)
        sizes = cfg.get("window_seconds", [10, 30])
        self.windows = WindowTracker(list(sizes), float(cfg.get("gaze_jump_threshold", 0.25)))
        self.clip_planner = ClipPlanner(cfg)
        self.origin_t: float | None = 0.0
        self.window_rows: list[dict[str, Any]] = []
        self.clip_jobs: list[ClipJob] = []
        self.clip_rows: list[dict[str, Any]] = []
        self.labels: list[dict[str, Any]] = []
        self.camera_errors: list[dict[str, Any]] = []
        self.last_state = "unknown"
        self.last_t: float | None = None

    def iso_for(self, t: float) -> str:
        if self.origin_t is None:
            return to_iso(self.started_at, self.tz_name)
        return to_iso(add_seconds(self.started_at, t - self.origin_t), self.tz_name)

    def set_calibration(self, calibration: Calibration) -> None:
        self.calibration = calibration

    def add_camera_error(self, t: float, message: str) -> None:
        self.camera_errors.append({"at": self.iso_for(t), "message": message})

    def add_label(self, t: float, focused: bool, source: str) -> None:
        self.labels.append(
            {
                "at": self.iso_for(t),
                "focused": bool(focused),
                "source": source,
            }
        )

    def _provisional_segments(self, end_t: float) -> list[TimelineSegment]:
        segments = list(self.smoother.segments)
        start = self.smoother.segment_start
        if start is not None and end_t > start:
            segments.append(TimelineSegment(start, end_t, self.smoother.current))
        return segments

    def add_observation(self, obs: Observation) -> str:
        if not obs.camera_ok:
            self.add_camera_error(obs.t, "camera frame missing or unreadable")
        state = self.smoother.update(obs, self.calibration)
        self.windows.add(obs, state)
        self.clip_jobs.extend(self.clip_planner.update(obs.t, state))
        self.window_rows.extend(
            self.windows.collect_ready(
                obs.t,
                self._provisional_segments(obs.t),
                self.iso_for,
            )
        )
        self.last_state = state
        self.last_t = obs.t
        return state

    def add_saved_clip(self, job: ClipJob, file_path: str) -> None:
        self.clip_rows.append(
            {
                "start": self.iso_for(job.start_t),
                "end": self.iso_for(job.end_t),
                "trigger_state": job.trigger_state,
                "file": file_path,
            }
        )

    def finish(self, ended_at: datetime, end_t: float | None = None) -> dict[str, Any]:
        t = end_t if end_t is not None else self.last_t
        if t is None:
            t = 0.0
            if self.origin_t is None:
                self.origin_t = 0.0
        self.clip_jobs.extend(self.clip_planner.finish(t, self.last_state))
        segments = self.smoother.finish(t)
        self.window_rows.extend(
            self.windows.collect_ready(
                t,
                segments,
                self.iso_for,
                force=True,
            )
        )
        timeline = [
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
            "calibration": self.calibration.as_dict(),
            "timeline": timeline,
            "windows": self.window_rows,
            "clips": self.clip_rows,
            "labels": self.labels,
            "camera_errors": self.camera_errors,
        }


def replay_observations(
    cfg: dict[str, Any],
    observations: list[Observation],
    session_id: str,
    started_at: datetime,
    calibration: Calibration,
    on_clip: Callable[[ClipJob], str | None] | None = None,
) -> dict[str, Any]:
    recorder = SessionRecorder(cfg, session_id, started_at, calibration)
    for obs in observations:
        recorder.add_observation(obs)
        while recorder.clip_jobs:
            job = recorder.clip_jobs.pop(0)
            path = on_clip(job) if on_clip else f"synthetic://{job.trigger_state}-{job.trigger_t:.1f}.mp4"
            if path:
                recorder.add_saved_clip(job, path)
    ended = add_seconds(started_at, (observations[-1].t - observations[0].t) if observations else 0.0)
    session = recorder.finish(ended, observations[-1].t if observations else 0.0)
    while recorder.clip_jobs:
        job = recorder.clip_jobs.pop(0)
        path = on_clip(job) if on_clip else f"synthetic://{job.trigger_state}-{job.trigger_t:.1f}.mp4"
        if path:
            recorder.add_saved_clip(job, path)
    session["clips"] = recorder.clip_rows
    return session
