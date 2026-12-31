from __future__ import annotations

from datetime import datetime

from focuscam.hotkeys import parse_hotkey
from focuscam.labels import DebouncedPress
from focuscam.output import validate_session
from focuscam.recorder import SessionRecorder
from focuscam.timeutil import zone
from tests.conftest import obs


def test_label_hotkeys_parse():
    slipped = parse_hotkey("ctrl+shift+l")
    start = parse_hotkey("ctrl+shift+s")
    assert slipped is not None and start is not None
    assert slipped[1] == 0x4C
    assert start[1] == 0x53


def test_focus_start_and_slipped_labels_record(cfg):
    started = datetime(2026, 12, 31, 9, 0, tzinfo=zone())
    recorder = SessionRecorder(cfg, "label-1", started)
    recorder.set_video(None, start_t=0.0)
    recorder.add_observation(obs(0.0))
    start = recorder.add_label(4.0, "focus_start")
    slip = recorder.add_label(12.0, "slipped")
    assert start["type"] == "focus_start"
    assert slip["type"] == "slipped"
    assert slip["video_offset_seconds"] == 12.0
    session = recorder.finish(started, 12.0)
    validate_session(session)
    assert [item["type"] for item in session["labels"]] == ["focus_start", "slipped"]


def test_label_debounce_ignores_presses_within_3_seconds(cfg):
    started = datetime(2026, 12, 31, 9, 0, tzinfo=zone())
    recorder = SessionRecorder(cfg, "label-2", started)
    recorder.add_observation(obs(1.0))
    first = recorder.add_label(10.0, "slipped")
    blocked = recorder.add_label(12.5, "slipped")
    later = recorder.add_label(13.1, "slipped")
    assert first is not None
    assert blocked is None
    assert later is not None
    assert len(recorder.labels) == 2


def test_marker_accepts_only_after_debounce_window():
    marker = DebouncedPress(3.0)
    assert marker.accept(0.0) is True
    assert marker.accept(2.9) is False
    assert marker.accept(3.0) is True
