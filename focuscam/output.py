"""focus-vision.json schema, validation, and atomic writes."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from focuscam.constants import FORBIDDEN_WRITE_NAMES, STATES
from focuscam.timeutil import parse_iso

SESSION_KEYS = (
    "session_id",
    "started_at",
    "ended_at",
    "calibration",
    "timeline",
    "windows",
    "clips",
    "labels",
    "camera_errors",
    "video",
)

VIDEO_KEYS = (
    "file",
    "width",
    "height",
    "fps",
    "codec",
    "started_at",
    "frame_count",
)

WINDOW_FEATURE_KEYS = (
    "head_movement_rate",
    "blink_rate",
    "gaze_jump_count",
    "fidget_motion_energy",
    "seconds_per_state",
)


class SchemaError(ValueError):
    pass


def assert_safe_write_path(path: str | Path) -> Path:
    target = Path(path)
    if target.name in FORBIDDEN_WRITE_NAMES:
        raise PermissionError(
            f"FocusCam must never write {target.name}. "
            "That file belongs to Jarvis."
        )
    return target


def atomic_write_json(path: str | Path, data: Any) -> Path:
    """Write JSON via a temp file and rename so readers never see a partial file."""
    target = assert_safe_write_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{target.name}.",
        suffix=".tmp",
        dir=str(target.parent),
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return target


def empty_document() -> dict[str, Any]:
    return {"version": 1, "sessions": []}


def load_document(path: str | Path) -> dict[str, Any]:
    target = Path(path)
    if not target.exists():
        return empty_document()
    with target.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise SchemaError("focus-vision.json must be a JSON object")
    data.setdefault("version", 1)
    data.setdefault("sessions", [])
    return data


def append_session(path: str | Path, session: dict[str, Any]) -> dict[str, Any]:
    document = load_document(path)
    document["version"] = 1
    document.setdefault("sessions", [])
    document["sessions"].append(session)
    validate_document(document)
    atomic_write_json(path, document)
    return document


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise SchemaError(message)


def _check_timestamp(value: Any, field: str, allow_null: bool = False) -> None:
    if value is None:
        _require(allow_null, f"{field} is missing")
        return
    _require(isinstance(value, str), f"{field} must be an ISO timestamp string")
    try:
        parse_iso(value)
    except ValueError as exc:
        raise SchemaError(f"{field} is not a valid ISO timestamp: {value}") from exc


def _check_nullable_number(value: Any, field: str) -> None:
    if value is None:
        return
    _require(isinstance(value, (int, float)) and not isinstance(value, bool), f"{field} must be a number or null")


def validate_session(session: dict[str, Any]) -> None:
    _require(isinstance(session, dict), "session must be an object")
    for key in SESSION_KEYS:
        _require(key in session, f"session missing {key}")
    _require(isinstance(session["session_id"], str) and session["session_id"], "session_id must be a non-empty string")
    _check_timestamp(session["started_at"], "started_at")
    _check_timestamp(session["ended_at"], "ended_at", allow_null=True)

    calibration = session["calibration"]
    _require(isinstance(calibration, dict), "calibration must be an object")
    for angle in ("yaw", "pitch", "roll", "gaze_x", "gaze_y"):
        _require(angle in calibration, f"calibration missing {angle}")
        _check_nullable_number(calibration[angle], f"calibration.{angle}")

    _require(isinstance(session["timeline"], list), "timeline must be a list")
    for index, item in enumerate(session["timeline"]):
        _require(isinstance(item, dict), f"timeline[{index}] must be an object")
        _check_timestamp(item.get("start"), f"timeline[{index}].start")
        _check_timestamp(item.get("end"), f"timeline[{index}].end")
        _require(item.get("state") in STATES, f"timeline[{index}].state is invalid")

    _require(isinstance(session["windows"], list), "windows must be a list")
    for index, window in enumerate(session["windows"]):
        _require(isinstance(window, dict), f"windows[{index}] must be an object")
        _check_timestamp(window.get("start"), f"windows[{index}].start")
        _check_timestamp(window.get("end"), f"windows[{index}].end")
        for key in WINDOW_FEATURE_KEYS:
            _require(key in window, f"windows[{index}] missing {key}")
        for key in ("head_movement_rate", "blink_rate", "gaze_jump_count", "fidget_motion_energy"):
            _check_nullable_number(window[key], f"windows[{index}].{key}")
        seconds = window["seconds_per_state"]
        if seconds is None:
            continue
        _require(isinstance(seconds, dict), f"windows[{index}].seconds_per_state must be an object or null")
        for state in STATES:
            _require(state in seconds, f"windows[{index}].seconds_per_state missing {state}")
            _check_nullable_number(seconds[state], f"windows[{index}].seconds_per_state.{state}")

    _require(isinstance(session["clips"], list), "clips must be a list")
    for index, clip in enumerate(session["clips"]):
        _require(isinstance(clip, dict), f"clips[{index}] must be an object")
        _check_timestamp(clip.get("start"), f"clips[{index}].start")
        _check_timestamp(clip.get("end"), f"clips[{index}].end")
        _require(clip.get("trigger_state") in STATES, f"clips[{index}].trigger_state is invalid")
        file_value = clip.get("file")
        _require(
            file_value is None or (isinstance(file_value, str) and file_value),
            f"clips[{index}].file must be a path or null",
        )

    _require(isinstance(session["labels"], list), "labels must be a list")
    for index, label in enumerate(session["labels"]):
        _require(isinstance(label, dict), f"labels[{index}] must be an object")
        if label.get("type") == "lost_focus":
            _check_timestamp(label.get("t"), f"labels[{index}].t")
            _check_nullable_number(label.get("video_offset_seconds"), f"labels[{index}].video_offset_seconds")
            _require(
                isinstance(label.get("video_offset_seconds"), (int, float))
                and not isinstance(label.get("video_offset_seconds"), bool),
                f"labels[{index}].video_offset_seconds must be a number",
            )
            _require(label.get("state_at_press") in STATES, f"labels[{index}].state_at_press is invalid")
            continue
        _check_timestamp(label.get("at"), f"labels[{index}].at")
        _require(isinstance(label.get("focused"), bool), f"labels[{index}].focused must be true or false")
        _require(isinstance(label.get("source"), str) and label["source"], f"labels[{index}].source must be a string")

    _require(isinstance(session["camera_errors"], list), "camera_errors must be a list")

    video = session["video"]
    if video is None:
        return
    _require(isinstance(video, dict), "video must be an object or null")
    for key in VIDEO_KEYS:
        _require(key in video, f"video missing {key}")
    _require(isinstance(video["file"], str) and video["file"], "video.file must be a path")
    for key in ("width", "height", "fps", "frame_count"):
        _require(
            isinstance(video[key], (int, float)) and not isinstance(video[key], bool),
            f"video.{key} must be a number",
        )
    _require(isinstance(video["codec"], str) and video["codec"], "video.codec must be a string")
    _check_timestamp(video.get("started_at"), "video.started_at")


def validate_document(document: dict[str, Any]) -> None:
    _require(isinstance(document, dict), "document must be an object")
    _require(document.get("version") == 1, "version must be 1")
    _require(isinstance(document.get("sessions"), list), "sessions must be a list")
    for session in document["sessions"]:
        validate_session(session)


def missing_feature_window(start: str, end: str, window_seconds: int) -> dict[str, Any]:
    """A window with no usable samples. Features are null, never 0."""
    return {
        "start": start,
        "end": end,
        "window_seconds": window_seconds,
        "head_movement_rate": None,
        "blink_rate": None,
        "gaze_jump_count": None,
        "fidget_motion_energy": None,
        "seconds_per_state": None,
    }
