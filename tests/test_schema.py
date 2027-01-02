from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest

from focuscam.output import SchemaError, append_session, validate_document
from focuscam.recorder import replay_observations
from focuscam.selftest import build_synthetic_session
from focuscam.timeutil import zone


def test_synthetic_session_matches_schema(cfg, tmp_path: Path):
    started = datetime(2026, 12, 31, 9, 0, tzinfo=zone())
    session = replay_observations(cfg, build_synthetic_session(cfg), "schema-1", started)
    path = tmp_path / "focus-vision.json"
    document = append_session(path, session)
    validate_document(document)
    loaded = json.loads(path.read_text(encoding="utf-8"))
    row = loaded["sessions"][0]
    assert loaded["version"] == 1
    assert row["session_id"] == "schema-1"
    assert "presence" in row
    assert "windows" not in row
    assert "calibration" not in row
    assert row["video"] is None
    assert all(item["state"] in {"present", "away_from_desk"} for item in row["presence"])


def test_schema_rejects_raw_features_in_jarvis_file(cfg, tmp_path: Path):
    started = datetime(2026, 12, 31, 9, 0, tzinfo=zone())
    session = replay_observations(cfg, build_synthetic_session(cfg), "schema-2", started)
    session["windows"] = []
    with pytest.raises(SchemaError):
        append_session(tmp_path / "focus-vision.json", session)


def test_schema_rejects_window_titles(cfg, tmp_path: Path):
    started = datetime(2026, 12, 31, 9, 0, tzinfo=zone())
    session = replay_observations(cfg, build_synthetic_session(cfg), "schema-3", started)
    session["distracting_app_spans"] = [
        {
            "start": session["started_at"],
            "end": session["ended_at"],
            "category": "youtube",
            "title": "secret video",
        }
    ]
    with pytest.raises(SchemaError):
        append_session(tmp_path / "focus-vision.json", session)
