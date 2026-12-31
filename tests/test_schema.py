from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest

from focuscam.output import SchemaError, append_session, validate_document
from focuscam.recorder import replay_observations
from focuscam.selftest import build_synthetic_session
from focuscam.timeutil import zone


def test_synthetic_session_matches_schema(cfg, calibration, tmp_path: Path):
    started = datetime(2026, 12, 31, 9, 0, tzinfo=zone())
    session = replay_observations(
        cfg,
        build_synthetic_session(cfg),
        "schema-1",
        started,
        calibration,
    )
    path = tmp_path / "focus-vision.json"
    document = append_session(path, session)
    validate_document(document)
    loaded = json.loads(path.read_text(encoding="utf-8"))
    assert loaded["version"] == 1
    assert loaded["sessions"][0]["session_id"] == "schema-1"
    assert loaded["sessions"][0]["started_at"].endswith("-06:00") or loaded["sessions"][0]["started_at"].endswith("-05:00")
    assert "video" in loaded["sessions"][0]
    assert loaded["sessions"][0]["video"] is None


def test_schema_rejects_zero_for_missing_feature(cfg, calibration, tmp_path: Path):
    started = datetime(2026, 12, 31, 9, 0, tzinfo=zone())
    session = replay_observations(cfg, build_synthetic_session(cfg), "schema-2", started, calibration)
    session["windows"][0]["head_movement_rate"] = "missing"
    with pytest.raises(SchemaError):
        append_session(tmp_path / "focus-vision.json", session)
