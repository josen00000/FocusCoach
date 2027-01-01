from __future__ import annotations

import json
from pathlib import Path

import pytest

from focuscam.output import SchemaError
from focuscam.status import (
    AwayClock,
    StatusBoard,
    build_status,
    sanitize_error,
    validate_status,
    write_status,
)


def test_status_schema_and_enums():
    payload = build_status(
        camera="ready",
        session_id=None,
        presence="unknown",
        away_seconds=0,
        marks=[],
        video_saved=False,
        last_error=None,
        updated_at="2026-12-31T09:00:00.000-06:00",
    )
    validate_status(payload)
    assert payload["updated_at"].endswith("-06:00") or payload["updated_at"].endswith("-05:00")
    with pytest.raises(SchemaError):
        bad = dict(payload)
        bad["camera"] = "online"
        validate_status(bad)


def test_status_atomic_write(tmp_path: Path):
    path = tmp_path / "focuscam-status.json"
    payload = build_status(
        camera="recording",
        session_id="sess-1",
        presence="at_desk",
        away_seconds=0,
        marks=[{"type": "slipped", "t": "2026-12-31T09:10:00.000-06:00", "source": "hotkey"}],
        video_saved=False,
        last_error=None,
        updated_at="2026-12-31T09:10:01.000-06:00",
    )
    write_status(str(path), payload)
    loaded = json.loads(path.read_text(encoding="utf-8"))
    assert loaded["camera"] == "recording"
    assert list(tmp_path.glob("*.tmp")) == []


def test_status_strips_paths_and_rejects_titles():
    assert sanitize_error(r"Could not open C:\Users\josen\Josenfile\FocusCam\videos\a.mp4") == "Could not open [path]"
    payload = build_status(
        camera="error",
        session_id="sess-1",
        presence="unknown",
        away_seconds=0,
        marks=[],
        video_saved=False,
        last_error=r"failed at C:\Users\josen\clip.mp4",
        updated_at="2026-12-31T09:00:00.000-06:00",
    )
    assert "C:\\" not in payload["last_error"]
    assert "[path]" in payload["last_error"]
    leaked = dict(payload)
    leaked["title"] = "YouTube"
    with pytest.raises(SchemaError):
        validate_status(leaked)


def test_marks_limited_to_current_or_last_session(cfg, tmp_path: Path):
    cfg = dict(cfg)
    cfg["status_path"] = str(tmp_path / "focuscam-status.json")
    board = StatusBoard(cfg)
    board.begin_session("sess-1")
    board.update_live(
        10.0,
        "present",
        True,
        [
            {"type": "focus_start", "t": "2026-12-31T09:00:00.000-06:00", "source": "session_start"},
            {"type": "slipped", "t": "2026-12-31T09:10:00.000-06:00", "source": "hotkey"},
        ],
    )
    first = board.snapshot()
    assert [item["type"] for item in first["marks"]] == ["slipped"]
    board.set_saved("sess-1", first["marks"], True, 0)
    board.begin_session("sess-2")
    second = board.snapshot()
    assert second["session_id"] == "sess-2"
    assert second["marks"] == []


def test_away_seconds_accumulate():
    clock = AwayClock()
    assert clock.update(0.0, "at_desk") == 0
    clock.update(5.0, "away")
    assert clock.seconds(12.0) == 7
    clock.update(12.0, "at_desk")
    assert clock.seconds() == 7
    clock.update(20.0, "away")
    assert clock.seconds(23.0) == 10
