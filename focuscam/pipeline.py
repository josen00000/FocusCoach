"""Live session loop: camera on only while a session is running."""

from __future__ import annotations

import threading
import time
import uuid
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import cv2

from focuscam.calibrate import Calibrator
from focuscam.camera import Camera
from focuscam.clips import clip_day_dir, clip_filename, enforce_retention, write_mp4
from focuscam.detect import DetectorBundle, models_ready
from focuscam.labels import LabelScheduler
from focuscam.output import append_session, validate_session
from focuscam.recorder import SessionRecorder
from focuscam.sessions import load_jarvis_sessions, match_jarvis_session
from focuscam.timeutil import now, to_iso
from focuscam.types import Observation


class SessionController:
    def __init__(self, cfg: dict[str, Any], status_cb: Callable[[dict[str, Any]], None] | None = None):
        self.cfg = cfg
        self.status_cb = status_cb or (lambda _status: None)
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._label_answer: bool | None = None
        self._label_event = threading.Event()
        self.running = False
        self.current_state = "unknown"
        self.camera_on = False

    def start(
        self,
        session_id: str | None = None,
        planned_minutes: float | None = None,
        source: str = "manual",
    ) -> None:
        if self.running:
            return
        self._stop.clear()
        self.running = True
        self._thread = threading.Thread(
            target=self._run,
            kwargs={
                "session_id": session_id,
                "planned_minutes": planned_minutes or float(self.cfg.get("planned_minutes_default", 45)),
                "source": source,
            },
            name="focuscam-session",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=8)
        self.running = False
        self.camera_on = False

    def answer_label(self, focused: bool) -> None:
        self._label_answer = focused
        self._label_event.set()

    def _emit(self, **payload: Any) -> None:
        payload.setdefault("camera_on", self.camera_on)
        payload.setdefault("state", self.current_state)
        payload.setdefault("running", self.running)
        self.status_cb(payload)

    def _run(self, session_id: str | None, planned_minutes: float, source: str) -> None:
        tz_name = self.cfg.get("timezone", "America/Chicago")
        started_at = now(tz_name)
        own_id = session_id or f"focuscam-{uuid.uuid4().hex[:12]}"
        recorder = SessionRecorder(self.cfg, own_id, started_at)
        camera = None
        detectors = None
        frames: deque[tuple[float, Any]] = deque()
        try:
            if not models_ready(self.cfg):
                raise RuntimeError("Models are missing. Run setup again so the models folder is filled.")
            camera = Camera(int(self.cfg.get("camera_index", 0)))
            detectors = DetectorBundle(self.cfg)
            self.camera_on = True
            self._emit(phase="calibrating", message="Look at the center of the screen")
            self._calibrate_and_track(
                camera,
                detectors,
                recorder,
                frames,
                planned_minutes,
            )
        except Exception as exc:
            recorder.add_camera_error(recorder.last_t or 0.0, str(exc))
            self._emit(phase="error", message=str(exc))
        finally:
            if detectors is not None:
                detectors.close()
            if camera is not None:
                camera.close()
            self.camera_on = False
            ended_at = now(tz_name)
            session = recorder.finish(ended_at, recorder.last_t)
            self._save_pending_clips(recorder, frames, started_at)
            session["clips"] = recorder.clip_rows
            self._match_and_write(session)
            self.running = False
            self._emit(phase="idle", message="Session saved", camera_on=False, running=False)

    def _calibrate_and_track(self, camera, detectors, recorder, frames, planned_minutes: float) -> None:
        calibrator = Calibrator(float(self.cfg["calibration_seconds"]), self.cfg.get("timezone", "America/Chicago"))
        face_interval = 1.0 / float(self.cfg["face_fps"])
        object_interval = 1.0 / float(self.cfg["object_fps"])
        capture_interval = 1.0 / float(self.cfg["capture_fps"])
        clip_keep = float(self.cfg["clip_before_seconds"]) + float(self.cfg["clip_after_seconds"]) + 2.0
        t0 = time.monotonic()
        calibrator.start(0.0)
        last_face = -999.0
        last_objects = -999.0
        last_timestamp_ms = -1
        previous: Observation | None = None
        calibrated = False
        scheduler = LabelScheduler(self.cfg, planned_minutes)
        prompt_open = False

        while not self._stop.is_set():
            loop_started = time.monotonic()
            t = loop_started - t0
            frame = camera.read()
            if frame is None:
                obs = Observation(t=t, camera_ok=False)
                recorder.add_observation(obs)
                self.current_state = recorder.last_state
                self._emit(phase="tracking", message="Camera frame missing")
                time.sleep(capture_interval)
                continue

            motion = camera.motion_energy(frame)
            small = cv2.resize(
                frame,
                (int(self.cfg["clip_width"]), int(self.cfg["clip_height"])),
            )
            frames.append((t, small))
            while frames and t - frames[0][0] > clip_keep:
                frames.popleft()

            timestamp_ms = int(t * 1000)
            if timestamp_ms <= last_timestamp_ms:
                timestamp_ms = last_timestamp_ms + 1
            last_timestamp_ms = timestamp_ms

            run_face = (t - last_face) >= face_interval
            run_objects = (t - last_objects) >= object_interval
            obs = detectors.observe(
                frame,
                t,
                timestamp_ms,
                run_face=run_face,
                run_objects=run_objects,
                motion_energy=motion,
                previous=previous,
            )
            if run_face:
                last_face = t
            if run_objects:
                last_objects = t
            previous = obs

            if not calibrated:
                calibrator.add(obs)
                self._emit(phase="calibrating", message="Look at the center of the screen")
                if calibrator.done(t):
                    recorder.set_calibration(calibrator.result(now(self.cfg.get("timezone", "America/Chicago"))))
                    calibrated = True
                    self._emit(phase="tracking", message="Calibration saved")
                elapsed = time.monotonic() - loop_started
                time.sleep(max(0.0, capture_interval - elapsed))
                continue

            state = recorder.add_observation(obs)
            self.current_state = state
            self._flush_ready_clips(recorder, frames)
            if scheduler.due(t) and not prompt_open:
                prompt_open = True
                self._label_event.clear()
                self._label_answer = None
                self._emit(phase="label", message="Focused right now? Y/N")
            if prompt_open and self._label_event.is_set():
                if self._label_answer is not None:
                    recorder.add_label(t, self._label_answer, "prompt")
                prompt_open = False
                self._emit(phase="tracking", message=state)
            else:
                self._emit(phase="tracking", message=state)

            elapsed = time.monotonic() - loop_started
            time.sleep(max(0.0, capture_interval - elapsed))

        if not calibrated:
            recorder.set_calibration(calibrator.result(now(self.cfg.get("timezone", "America/Chicago"))))

    def _flush_ready_clips(self, recorder: SessionRecorder, frames: deque) -> None:
        if not self.cfg.get("save_clips", True):
            recorder.clip_jobs.clear()
            return
        ready = list(recorder.clip_jobs)
        recorder.clip_jobs.clear()
        for job in ready:
            path = self._write_clip(job, frames)
            if path:
                recorder.add_saved_clip(job, path)

    def _save_pending_clips(self, recorder: SessionRecorder, frames: deque, started_at: datetime) -> None:
        del started_at
        self._flush_ready_clips(recorder, frames)

    def _write_clip(self, job, frames: deque) -> str | None:
        selected = [frame for t, frame in frames if job.start_t <= t <= job.end_t]
        if not selected:
            return None
        when = now(self.cfg.get("timezone", "America/Chicago"))
        folder = clip_day_dir(self.cfg["clips_dir"], when)
        path = folder / clip_filename(when, job.trigger_state)
        write_mp4(
            path,
            selected,
            fps=float(self.cfg.get("clip_fps", 8)),
            size=(int(self.cfg["clip_width"]), int(self.cfg["clip_height"])),
        )
        enforce_retention(
            self.cfg["clips_dir"],
            float(self.cfg["clip_retention_days"]),
            float(self.cfg["clip_disk_cap_gb"]),
        )
        return str(path)

    def _match_and_write(self, session: dict[str, Any]) -> None:
        if session.get("ended_at"):
            matched = match_jarvis_session(
                session["started_at"],
                session["ended_at"],
                load_jarvis_sessions(self.cfg["sessions_path"]),
            )
            if matched:
                session["session_id"] = matched
        validate_session(session)
        append_session(self.cfg["output_path"], session)
