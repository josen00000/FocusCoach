"""Jarvis-facing FocusCam status file. No titles, paths, or app names."""

from __future__ import annotations

import json
import re
import threading
from typing import Any

from focuscam.output import SchemaError, atomic_write_json
from focuscam.timeutil import now, parse_iso, to_iso

CAMERA_STATES = ("ready", "starting", "recording", "saving", "saved", "error")
PRESENCE_STATES = ("at_desk", "away", "unknown")
MARK_TYPES = ("slipped", "back_to_focus")
MARK_SOURCES = ("jarvis", "hotkey")

STATUS_KEYS = (
    "updated_at",
    "camera",
    "session_id",
    "presence",
    "away_seconds",
    "marks",
    "video_saved",
    "last_error",
)

_PATH_RE = re.compile(
    r"(?:[A-Za-z]:\\|\\\\|/)[^\s\"']+|file://\S+",
    re.IGNORECASE,
)


def sanitize_error(message: str | None) -> str | None:
    if message is None:
        return None
    text = _PATH_RE.sub("[path]", str(message))
    text = re.sub(r"\s+", " ", text).strip()
    return text or None


def public_marks(labels: list[dict[str, Any]]) -> list[dict[str, Any]]:
    marks = []
    for label in labels:
        if label.get("type") not in MARK_TYPES:
            continue
        source = label.get("source")
        if source not in MARK_SOURCES:
            continue
        marks.append(
            {
                "type": label["type"],
                "t": label["t"],
                "source": source,
            }
        )
    return marks


def map_presence(live_state: str | None, camera_ok: bool, in_session: bool) -> str:
    if not in_session or not camera_ok:
        return "unknown"
    if live_state == "away_from_desk":
        return "away"
    if live_state == "present":
        return "at_desk"
    return "unknown"


class AwayClock:
    def __init__(self) -> None:
        self.total = 0.0
        self._away_since: float | None = None

    def update(self, t: float, presence: str) -> int:
        if presence == "away":
            if self._away_since is None:
                self._away_since = t
        elif self._away_since is not None:
            self.total += max(0.0, t - self._away_since)
            self._away_since = None
        return self.seconds(t)

    def seconds(self, t: float | None = None) -> int:
        extra = 0.0
        if self._away_since is not None and t is not None:
            extra = max(0.0, t - self._away_since)
        return int(self.total + extra)

    def reset(self) -> None:
        self.total = 0.0
        self._away_since = None


def build_status(
    *,
    camera: str,
    session_id: str | None,
    presence: str,
    away_seconds: int,
    marks: list[dict[str, Any]],
    video_saved: bool,
    last_error: str | None,
    tz_name: str = "America/Chicago",
    updated_at: str | None = None,
) -> dict[str, Any]:
    payload = {
        "updated_at": updated_at or to_iso(now(tz_name), tz_name),
        "camera": camera,
        "session_id": session_id,
        "presence": presence,
        "away_seconds": int(away_seconds),
        "marks": public_marks(marks),
        "video_saved": bool(video_saved),
        "last_error": sanitize_error(last_error),
    }
    validate_status(payload)
    return payload


def validate_status(payload: dict[str, Any]) -> None:
    if not isinstance(payload, dict):
        raise SchemaError("status must be an object")
    for key in STATUS_KEYS:
        if key not in payload:
            raise SchemaError(f"status missing {key}")
    parse_iso(str(payload["updated_at"]))
    if payload["camera"] not in CAMERA_STATES:
        raise SchemaError("camera state is invalid")
    if payload["session_id"] is not None and not isinstance(payload["session_id"], str):
        raise SchemaError("session_id must be a string or null")
    if payload["presence"] not in PRESENCE_STATES:
        raise SchemaError("presence is invalid")
    if not isinstance(payload["away_seconds"], int) or isinstance(payload["away_seconds"], bool):
        raise SchemaError("away_seconds must be an int")
    if payload["away_seconds"] < 0:
        raise SchemaError("away_seconds must be >= 0")
    if not isinstance(payload["marks"], list):
        raise SchemaError("marks must be a list")
    for index, mark in enumerate(payload["marks"]):
        if not isinstance(mark, dict):
            raise SchemaError(f"marks[{index}] must be an object")
        if mark.get("type") not in MARK_TYPES:
            raise SchemaError(f"marks[{index}].type is invalid")
        parse_iso(str(mark.get("t")))
        if mark.get("source") not in MARK_SOURCES:
            raise SchemaError(f"marks[{index}].source is invalid")
    if not isinstance(payload["video_saved"], bool):
        raise SchemaError("video_saved must be a bool")
    if payload["last_error"] is not None and not isinstance(payload["last_error"], str):
        raise SchemaError("last_error must be a string or null")
    blob = json.dumps(payload).lower()
    if "title" in payload or "app" in payload or '"title"' in blob or '"app"' in blob:
        raise SchemaError("status must not include titles or app names")
    if payload["last_error"] and _PATH_RE.search(payload["last_error"]):
        raise SchemaError("last_error must not include paths")


def write_status(path: str, payload: dict[str, Any]) -> None:
    validate_status(payload)
    atomic_write_json(path, payload)


class StatusBoard:
    """Current or last-session status for the Jarvis status file."""

    def __init__(self, cfg: dict[str, Any]):
        self.cfg = cfg
        self.tz_name = cfg.get("timezone", "America/Chicago")
        self.path = cfg["status_path"]
        self._lock = threading.Lock()
        self.camera = "ready"
        self.session_id: str | None = None
        self.presence = "unknown"
        self.away = AwayClock()
        self.marks: list[dict[str, Any]] = []
        self.video_saved = False
        self.last_error: str | None = None
        self.in_session = False
        self.camera_ok = False

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            if self.in_session:
                away = self.away.seconds()
                presence = self.presence
            elif self.camera == "saved":
                away = self.away.seconds()
                presence = "unknown"
            else:
                away = 0
                presence = "unknown"
            return build_status(
                camera=self.camera,
                session_id=self.session_id,
                presence=presence,
                away_seconds=away,
                marks=self.marks,
                video_saved=self.video_saved,
                last_error=self.last_error,
                tz_name=self.tz_name,
            )

    def write(self) -> dict[str, Any]:
        payload = self.snapshot()
        write_status(self.path, payload)
        return payload

    def set_idle_ready(self) -> None:
        with self._lock:
            self.camera = "ready"
            self.session_id = None
            self.presence = "unknown"
            self.in_session = False
            self.camera_ok = False
            self.away.reset()
            self.marks = []
            self.video_saved = False
            self.last_error = None

    def begin_session(self, session_id: str) -> None:
        with self._lock:
            self.camera = "starting"
            self.session_id = session_id
            self.presence = "unknown"
            self.in_session = True
            self.camera_ok = False
            self.away.reset()
            self.marks = []
            self.video_saved = False
            self.last_error = None

    def set_recording(self) -> None:
        with self._lock:
            if self.camera != "error":
                self.camera = "recording"

    def update_live(self, t: float, live_state: str, camera_ok: bool, labels: list[dict[str, Any]]) -> None:
        with self._lock:
            self.camera_ok = camera_ok
            self.presence = map_presence(live_state, camera_ok, self.in_session)
            if self.presence in {"away", "at_desk"}:
                self.away.update(t, self.presence)
            self.marks = public_marks(labels)

    def set_saving(self, t: float | None = None) -> None:
        with self._lock:
            if t is not None:
                self.away.update(t, "at_desk")
            self.camera = "saving"
            self.presence = "unknown"
            self.camera_ok = False

    def set_saved(self, session_id: str, labels: list[dict[str, Any]], video_saved: bool, away_seconds: int) -> None:
        with self._lock:
            self.camera = "saved"
            self.session_id = session_id
            self.presence = "unknown"
            self.in_session = False
            self.camera_ok = False
            self.marks = public_marks(labels)
            self.video_saved = bool(video_saved)
            self.away.total = float(away_seconds)
            self.away._away_since = None

    def set_error(self, message: str) -> None:
        with self._lock:
            self.camera = "error"
            self.last_error = sanitize_error(message)
            self.presence = "unknown"
