"""focus-vision.json schema, validation, and atomic writes."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from focuscam.constants import FORBIDDEN_WRITE_NAMES, LABEL_SOURCES, LABEL_TYPES, PRESENCE_STATES
from focuscam.timeutil import parse_iso

SESSION_KEYS = (
    "session_id",
    "started_at",
    "ended_at",
    "video",
    "presence",
    "labels",
    "distracting_app_spans",
    "aw_status",
    "camera_errors",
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

FORBIDDEN_SESSION_KEYS = (
    "windows",
    "timeline",
    "calibration",
    "clips",
    "features",
    "window_title",
    "app",
    "title",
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


def _contains_sensitive_text(session: dict[str, Any]) -> bool:
    blob = json.dumps(session)
    return '"title"' in blob or '"app"' in blob


def validate_session(session: dict[str, Any]) -> None:
    _require(isinstance(session, dict), "session must be an object")
    for key in SESSION_KEYS:
        _require(key in session, f"session missing {key}")
    for key in FORBIDDEN_SESSION_KEYS:
        _require(key not in session, f"session must not include {key}")
    _require(isinstance(session["session_id"], str) and session["session_id"], "session_id must be a non-empty string")
    _check_timestamp(session["started_at"], "started_at")
    _check_timestamp(session["ended_at"], "ended_at", allow_null=True)

    _require(isinstance(session["presence"], list), "presence must be a list")
    for index, item in enumerate(session["presence"]):
        _require(isinstance(item, dict), f"presence[{index}] must be an object")
        _check_timestamp(item.get("start"), f"presence[{index}].start")
        _check_timestamp(item.get("end"), f"presence[{index}].end")
        _require(item.get("state") in PRESENCE_STATES, f"presence[{index}].state is invalid")

    _require(isinstance(session["labels"], list), "labels must be a list")
    for index, label in enumerate(session["labels"]):
        _require(isinstance(label, dict), f"labels[{index}] must be an object")
        _require(label.get("type") in LABEL_TYPES, f"labels[{index}].type is invalid")
        _check_timestamp(label.get("t"), f"labels[{index}].t")
        _require(
            isinstance(label.get("video_offset_seconds"), (int, float))
            and not isinstance(label.get("video_offset_seconds"), bool),
            f"labels[{index}].video_offset_seconds must be a number",
        )
        _require(label.get("source") in LABEL_SOURCES, f"labels[{index}].source is invalid")

    _require(isinstance(session["distracting_app_spans"], list), "distracting_app_spans must be a list")
    for index, span in enumerate(session["distracting_app_spans"]):
        _require(isinstance(span, dict), f"distracting_app_spans[{index}] must be an object")
        _check_timestamp(span.get("start"), f"distracting_app_spans[{index}].start")
        _check_timestamp(span.get("end"), f"distracting_app_spans[{index}].end")
        _require(isinstance(span.get("category"), str) and span["category"], f"distracting_app_spans[{index}].category must be a string")
        _require("title" not in span and "app" not in span, f"distracting_app_spans[{index}] must not include titles or app names")

    _require(isinstance(session["aw_status"], str) and session["aw_status"], "aw_status must be a string")
    _require(isinstance(session["camera_errors"], list), "camera_errors must be a list")
    _require(not _contains_sensitive_text(session), "focus-vision.json must not include window titles or app names")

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
