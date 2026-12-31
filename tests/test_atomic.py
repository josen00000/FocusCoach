from __future__ import annotations

import json
from pathlib import Path

import pytest

from focuscam.output import append_session, atomic_write_json, empty_document, load_document


def test_atomic_write_round_trip(tmp_path: Path):
    path = tmp_path / "focus-vision.json"
    payload = empty_document()
    payload["sessions"].append({"session_id": "x"})
    atomic_write_json(path, payload)
    assert json.loads(path.read_text(encoding="utf-8"))["sessions"][0]["session_id"] == "x"
    leftovers = list(tmp_path.glob("*.tmp"))
    assert leftovers == []


def test_atomic_write_replaces_previous_complete_file(tmp_path: Path):
    path = tmp_path / "focus-vision.json"
    atomic_write_json(path, {"version": 1, "sessions": [{"n": 1}]})
    atomic_write_json(path, {"version": 1, "sessions": [{"n": 2}]})
    assert load_document(path)["sessions"][0]["n"] == 2


def test_never_writes_jarvis_owned_files(tmp_path: Path):
    for name in ("focus-sessions.json", "habit-checkins.json", "habit-status.js", "focus-active.json", "focus-marks.jsonl"):
        with pytest.raises(PermissionError):
            atomic_write_json(tmp_path / name, {"nope": True})
        assert not (tmp_path / name).exists()


def test_append_session_does_not_touch_neighbor_files(tmp_path: Path, cfg, calibration):
    from datetime import datetime

    from focuscam.recorder import replay_observations
    from focuscam.selftest import build_synthetic_session
    from focuscam.timeutil import zone

    neighbor = tmp_path / "focus-sessions.json"
    neighbor.write_text('{"sessions":[]}\n', encoding="utf-8")
    started = datetime(2026, 12, 31, 9, 0, tzinfo=zone())
    session = replay_observations(cfg, build_synthetic_session(cfg), "atomic-1", started)
    append_session(tmp_path / "focus-vision.json", session)
    assert neighbor.read_text(encoding="utf-8") == '{"sessions":[]}\n'
