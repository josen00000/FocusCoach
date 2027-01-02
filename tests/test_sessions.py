from __future__ import annotations

import json
from pathlib import Path

from focuscam.sessions import MarksTailer, SignalWatcher, match_jarvis_session, read_signal, safety_stop_seconds


def test_match_jarvis_session_by_overlap():
    sessions = [
        {
            "id": "morning",
            "started_at": "2026-12-31T09:00:00.000-06:00",
            "ended_at": "2026-12-31T09:45:00.000-06:00",
        },
        {
            "id": "later",
            "started_at": "2026-12-31T11:00:00.000-06:00",
            "ended_at": "2026-12-31T11:45:00.000-06:00",
        },
    ]
    matched = match_jarvis_session(
        "2026-12-31T09:01:00.000-06:00",
        "2026-12-31T09:44:00.000-06:00",
        sessions,
    )
    assert matched == "morning"


def test_no_match_when_times_do_not_overlap():
    sessions = [
        {
            "id": "morning",
            "started_at": "2026-12-31T09:00:00.000-06:00",
            "ended_at": "2026-12-31T09:45:00.000-06:00",
        }
    ]
    matched = match_jarvis_session(
        "2026-12-31T13:00:00.000-06:00",
        "2026-12-31T13:45:00.000-06:00",
        sessions,
    )
    assert matched is None


def test_signal_file_start_and_stop(tmp_path: Path):
    path = tmp_path / "focus-active.json"
    watcher = SignalWatcher(path)
    event, signal = watcher.poll()
    assert event is None
    assert signal is None

    path.write_text(
        json.dumps(
            {
                "session_id": "jarvis-1",
                "started_at": "2026-12-31T09:00:00.000-06:00",
                "planned_minutes": 45,
            }
        ),
        encoding="utf-8",
    )
    event, signal = watcher.poll()
    assert event == "start"
    assert signal["session_id"] == "jarvis-1"

    path.write_text(json.dumps({"active": False}), encoding="utf-8")
    event, signal = watcher.poll()
    assert event == "stop"
    assert signal is None

    path.write_text(
        json.dumps(
            {
                "session_id": "jarvis-2",
                "started_at": "2026-12-31T10:00:00.000-06:00",
                "planned_minutes": 45,
            }
        ),
        encoding="utf-8",
    )
    event, _ = watcher.poll()
    assert event == "start"
    path.unlink()
    event, signal = watcher.poll()
    assert event == "stop"
    assert read_signal(path) is None


def test_signal_active_true_starts(tmp_path: Path):
    path = tmp_path / "focus-active.json"
    path.write_text(
        json.dumps(
            {
                "active": True,
                "session_id": "jarvis-3",
                "started_at": "2026-12-31T09:00:00.000-06:00",
                "planned_minutes": 45,
            }
        ),
        encoding="utf-8",
    )
    signal = read_signal(path)
    assert signal is not None
    assert signal["session_id"] == "jarvis-3"


def test_marks_tail_filters_session_and_missing_file(tmp_path: Path):
    path = tmp_path / "focus-marks.jsonl"
    tailer = MarksTailer(path, "sess-1")
    assert tailer.poll() == []

    path.write_text(
        "\n".join(
            [
                json.dumps({"session_id": "other", "type": "slipped", "t": "2026-12-31T09:10:00.000-06:00"}),
                json.dumps({"session_id": "sess-1", "type": "slipped", "t": "2026-12-31T09:11:00.000-06:00"}),
                json.dumps({"session_id": "sess-1", "type": "back_to_focus", "t": "2026-12-31T09:12:00.000-06:00"}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    marks = tailer.poll()
    assert [item["type"] for item in marks] == ["slipped", "back_to_focus"]
    assert tailer.poll() == []


def test_safety_stop_is_planned_plus_15():
    assert safety_stop_seconds(45) == 60 * 60
    assert safety_stop_seconds(45, 15) == 3600
