"""Live session loop: camera on only while a session is running."""

from __future__ import annotations

import logging
import queue
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from focuscam.activitywatch import fetch_session_activity, write_aw_json
from focuscam.camera import Camera
from focuscam.detect import DetectorBundle, models_ready
from focuscam.features import aw_path, features_path, write_features_jsonl
from focuscam.output import append_session, validate_session
from focuscam.recorder import SessionRecorder
from focuscam.sessions import MarksTailer, load_jarvis_sessions, match_jarvis_session, safety_stop_seconds
from focuscam.status import StatusBoard
from focuscam.timeutil import now, to_iso
from focuscam.types import Observation
from focuscam.video import (
    SessionVideoWriter,
    disk_space_warning,
    enforce_video_retention,
    rename_session_video,
    video_day_dir,
    video_filename,
)

LOGGER = logging.getLogger("focuscam")


class SessionController:
    def __init__(self, cfg: dict[str, Any], status_cb: Callable[[dict[str, Any]], None] | None = None):
        self.cfg = cfg
        self.status_cb = status_cb or (lambda _status: None)
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._labels: queue.Queue[tuple[str, str]] = queue.Queue()
        self.running = False
        self.current_state = "present"
        self.camera_on = False
        self.disk_warning: str | None = None
        self.planned_minutes = float(cfg.get("planned_minutes_default", 45))
        self.safety_deadline_s = safety_stop_seconds(
            self.planned_minutes,
            float(cfg.get("safety_stop_extra_minutes", 15)),
        )
        self.status = StatusBoard(cfg)
        self.session_id: str | None = None

    def start(
        self,
        session_id: str | None = None,
        planned_minutes: float | None = None,
        source: str = "manual",
    ) -> None:
        del source
        if self.running:
            return
        self.planned_minutes = float(
            planned_minutes if planned_minutes is not None else self.cfg.get("planned_minutes_default", 45)
        )
        self.safety_deadline_s = safety_stop_seconds(
            self.planned_minutes,
            float(self.cfg.get("safety_stop_extra_minutes", 15)),
        )
        self._stop.clear()
        self.running = True
        own_id = session_id or f"focuscam-{uuid.uuid4().hex[:12]}"
        self.session_id = own_id
        self.status.begin_session(own_id)
        self.status.write()
        self._thread = threading.Thread(
            target=self._run,
            kwargs={"session_id": own_id},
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

    def mark_slipped(self) -> None:
        if self.running:
            self._labels.put(("slipped", "hotkey"))

    def mark_back_to_focus(self) -> None:
        if self.running:
            self._labels.put(("back_to_focus", "hotkey"))

    def mark_lost_focus(self) -> None:
        self.mark_slipped()

    def _emit(self, **payload: Any) -> None:
        payload.setdefault("camera_on", self.camera_on)
        payload.setdefault("state", self.current_state)
        payload.setdefault("running", self.running)
        payload.setdefault("disk_warning", self.disk_warning)
        self.status_cb(payload)

    def _run(self, session_id: str | None) -> None:
        tz_name = self.cfg.get("timezone", "America/Chicago")
        started_at = now(tz_name)
        own_id = session_id or self.session_id or f"focuscam-{uuid.uuid4().hex[:12]}"
        recorder = SessionRecorder(self.cfg, own_id, started_at)
        camera = None
        detectors = None
        writer_box: list[SessionVideoWriter | None] = [None]
        try:
            if not models_ready(self.cfg):
                raise RuntimeError("Models are missing. Run setup again so the models folder is filled.")
            camera = Camera(
                int(self.cfg.get("camera_index", 0)),
                width=int(self.cfg.get("video_width", 1280)),
                height=int(self.cfg.get("video_height", 720)),
                fps=float(self.cfg.get("video_fps", self.cfg.get("capture_fps", 10))),
            )
            detectors = DetectorBundle(self.cfg)
            self.camera_on = True
            self.status.set_recording()
            self.status.write()
            self._emit(phase="tracking", message="Collecting session data")
            self._track(camera, detectors, recorder, started_at, own_id, writer_box)
        except Exception as exc:
            recorder.add_camera_error(recorder.last_t or 0.0, str(exc))
            self.status.set_error(str(exc))
            self.status.write()
            self._emit(phase="error", message=str(exc))
        finally:
            writer = writer_box[0]
            if writer is not None:
                try:
                    closed = writer.close()
                    recorder.set_video(closed, recorder.video_start_t)
                    if closed is None:
                        recorder.add_camera_error(
                            recorder.last_t or 0.0,
                            "session video recording failed: no frames were written",
                        )
                except Exception as exc:
                    recorder.set_video(None)
                    recorder.add_camera_error(recorder.last_t or 0.0, f"session video close failed: {exc}")
            elif recorder.video is None and self.cfg.get("save_session_video", True):
                if not any("session video" in str(item.get("message", "")) for item in recorder.camera_errors):
                    recorder.add_camera_error(recorder.last_t or 0.0, "session video recording failed")
            if detectors is not None:
                detectors.close()
            if camera is not None:
                camera.close()
            self.camera_on = False
            self.status.set_saving(recorder.last_t)
            self.status.write()
            ended_at = now(tz_name)
            session = recorder.finish(ended_at, recorder.last_t)
            session["labels"] = recorder.labels
            session["video"] = recorder.video
            self._write_local_and_summary(session, recorder, started_at)
            self.status.set_saved(
                session["session_id"],
                recorder.labels,
                bool(session.get("video")),
                self.status.away.seconds(),
            )
            self.status.write()
            self.running = False
            self._emit(phase="idle", message="Session saved", camera_on=False, running=False)

    def _start_video(
        self,
        camera: Camera,
        recorder: SessionRecorder,
        started_at: datetime,
        session_id: str,
        t: float,
    ) -> SessionVideoWriter | None:
        if not self.cfg.get("save_session_video", True):
            return None
        try:
            enforce_video_retention(
                self.cfg["videos_dir"],
                float(self.cfg.get("video_retention_days", 30)),
            )
            warning = disk_space_warning(
                self.cfg["videos_dir"],
                float(self.cfg.get("video_disk_warn_gb", 5)),
            )
            if warning:
                self.disk_warning = warning
                recorder.add_camera_error(t, warning)
            note = camera.size_fallback_note()
            if note:
                recorder.add_camera_error(t, note)
            width = camera.frame_width or int(self.cfg.get("video_width", 1280))
            height = camera.frame_height or int(self.cfg.get("video_height", 720))
            folder = video_day_dir(self.cfg["videos_dir"], started_at)
            path = folder / video_filename(session_id)
            writer = SessionVideoWriter(
                path,
                fps=float(self.cfg.get("video_fps", 10)),
                size=(width, height),
                started_at=to_iso(now(self.cfg.get("timezone", "America/Chicago")), self.cfg.get("timezone", "America/Chicago")),
            )
            codec = writer.open()
            recorder.set_video(None, t)
            LOGGER.info("Session video started at %s with codec %s", path, codec)
            return writer
        except Exception as exc:
            recorder.set_video(None)
            recorder.add_camera_error(t, f"session video recording failed: {exc}")
            LOGGER.warning("Session video recording failed: %s", exc)
            return None

    def _drain_labels(self, recorder: SessionRecorder, t: float, marks: MarksTailer) -> str | None:
        message = None
        while True:
            try:
                label_type, source = self._labels.get_nowait()
            except queue.Empty:
                break
            label = recorder.add_label(t, label_type, source=source)
            if label:
                message = "Back to focus marked" if label_type == "back_to_focus" else "Slip marked"
                self._emit(phase=label_type, message=message)
        for mark in marks.poll():
            label_type = str(mark.get("type"))
            stamp = str(mark.get("t") or "")
            label = recorder.add_label(t, label_type, source="jarvis", timestamp=stamp or None)
            if label:
                message = "Back to focus marked" if label_type == "back_to_focus" else "Slip marked"
                self._emit(phase=label_type, message=message)
        return message

    def _track(
        self,
        camera,
        detectors,
        recorder,
        started_at: datetime,
        session_id: str,
        writer_box: list[SessionVideoWriter | None],
    ) -> None:
        face_interval = 1.0 / float(self.cfg["face_fps"])
        object_interval = 1.0 / float(self.cfg["object_fps"])
        pose_interval = 1.0 / float(self.cfg.get("pose_fps", 2))
        hand_interval = 1.0 / float(self.cfg.get("hand_fps", 2))
        capture_interval = 1.0 / float(self.cfg["capture_fps"])
        t0 = time.monotonic()
        last_face = -999.0
        last_objects = -999.0
        last_pose = -999.0
        last_hands = -999.0
        last_timestamp_ms = -1
        last_disk_check = -999.0
        previous: Observation | None = None
        writer: SessionVideoWriter | None = None
        video_attempted = False
        marks = MarksTailer(self.cfg.get("marks_path", ""), session_id)

        while not self._stop.is_set():
            loop_started = time.monotonic()
            t = loop_started - t0
            if t >= self.safety_deadline_s:
                recorder.add_camera_error(t, "safety stop: planned_minutes + 15 elapsed")
                self._stop.set()
                break
            frame = camera.read()
            if frame is None:
                obs = Observation(t=t, camera_ok=False)
                recorder.add_observation(obs)
                self.current_state = recorder.last_state
                self._drain_labels(recorder, t, marks)
                self.status.update_live(t, recorder.last_state, False, recorder.labels)
                self._emit(phase="tracking", message="Camera frame missing")
                time.sleep(capture_interval)
                continue

            if not video_attempted:
                writer = self._start_video(camera, recorder, started_at, session_id, t)
                writer_box[0] = writer
                video_attempted = True

            if writer is not None:
                try:
                    writer.write(frame)
                except Exception as exc:
                    recorder.add_camera_error(t, f"session video recording failed: {exc}")
                    try:
                        writer.close()
                    except Exception:
                        pass
                    writer = None
                    writer_box[0] = None
                    recorder.set_video(None)

            if t - last_disk_check >= 10.0:
                warning = disk_space_warning(
                    self.cfg["videos_dir"],
                    float(self.cfg.get("video_disk_warn_gb", 5)),
                )
                self.disk_warning = warning
                last_disk_check = t

            motion = camera.motion_energy(frame)
            timestamp_ms = int(t * 1000)
            if timestamp_ms <= last_timestamp_ms:
                timestamp_ms = last_timestamp_ms + 1
            last_timestamp_ms = timestamp_ms

            run_face = (t - last_face) >= face_interval
            run_objects = (t - last_objects) >= object_interval
            run_pose = (t - last_pose) >= pose_interval
            run_hands = (t - last_hands) >= hand_interval
            obs = detectors.observe(
                frame,
                t,
                timestamp_ms,
                run_face=run_face,
                run_objects=run_objects,
                motion_energy=motion,
                previous=previous,
                run_pose=run_pose,
                run_hands=run_hands,
            )
            if run_face:
                last_face = t
            if run_objects:
                last_objects = t
            if run_pose:
                last_pose = t
            if run_hands:
                last_hands = t
            previous = obs

            state = recorder.add_observation(obs)
            self.current_state = state
            marked = self._drain_labels(recorder, t, marks)
            self.status.update_live(t, state, True, recorder.labels)
            if not marked:
                message = state
                if self.disk_warning:
                    message = f"{state}. {self.disk_warning}"
                self._emit(phase="tracking", message=message)

            elapsed = time.monotonic() - loop_started
            time.sleep(max(0.0, capture_interval - elapsed))

        writer_box[0] = writer

    def _rename_local(self, path: Path, new_session_id: str) -> Path:
        if not path.exists():
            return path
        target = path.with_name(path.name.replace(path.name.split(".")[0], new_session_id, 1))
        # Filenames are <session_id>.features.jsonl or <session_id>.aw.json
        suffix = ".features.jsonl" if path.name.endswith(".features.jsonl") else ".aw.json"
        target = path.with_name(f"{new_session_id}{suffix}")
        if path != target:
            path.replace(target)
        return target

    def _write_local_and_summary(self, session: dict[str, Any], recorder: SessionRecorder, started_at: datetime) -> None:
        data_root = self.cfg["data_dir"]
        session_id = session["session_id"]
        feat_file = features_path(data_root, started_at, session_id)
        write_features_jsonl(feat_file, recorder.window_rows)

        aw_payload = fetch_session_activity(self.cfg, session["started_at"], session["ended_at"])
        session["aw_status"] = aw_payload["aw_status"]
        session["distracting_app_spans"] = aw_payload.get("distracting_app_spans") or []
        aw_file = aw_path(data_root, started_at, session_id)
        write_aw_json(aw_file, aw_payload)

        if session.get("ended_at"):
            matched = match_jarvis_session(
                session["started_at"],
                session["ended_at"],
                load_jarvis_sessions(self.cfg["sessions_path"]),
            )
            if matched:
                session["session_id"] = matched
                session["video"] = rename_session_video(session.get("video"), matched)
                self._rename_local(feat_file, matched)
                self._rename_local(aw_file, matched)
        validate_session(session)
        append_session(self.cfg["output_path"], session)
