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
    back = parse_hotkey("ctrl+shift+b")
    assert slipped is not None and back is not None
    assert slipped[1] == 0x4C
    assert back[1] == 0x42


def test_session_start_writes_implicit_focus_start(cfg):
    started = datetime(2026, 12, 31, 9, 0, tzinfo=zone())
    recorder = SessionRecorder(cfg, "label-1", started)
    recorder.set_video(None, start_t=0.0)
    recorder.add_observation(obs(0.0))
    slip = recorder.add_label(12.0, "slipped", source="hotkey")
    back = recorder.add_label(20.0, "back_to_focus", source="hotkey")
    assert recorder.labels[0]["type"] == "focus_start"
    assert recorder.labels[0]["source"] == "session_start"
    assert slip["type"] == "slipped"
    assert back["type"] == "back_to_focus"
    session = recorder.finish(started, 20.0)
    validate_session(session)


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
    assert [item["type"] for item in recorder.labels] == ["focus_start", "slipped", "slipped"]


def test_marker_accepts_only_after_debounce_window():
    marker = DebouncedPress(3.0)
    assert marker.accept(0.0) is True
    assert marker.accept(2.9) is False
    assert marker.accept(3.0) is True
