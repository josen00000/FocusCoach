from __future__ import annotations

from datetime import datetime

from focuscam.hotkeys import parse_hotkey
from focuscam.labels import LostFocusMarker
from focuscam.output import validate_session
from focuscam.recorder import SessionRecorder
from focuscam.timeutil import zone
from tests.conftest import obs


def test_lost_focus_hotkey_parses():
    parsed = parse_hotkey("ctrl+shift+l")
    assert parsed is not None
    mods, vk = parsed
    assert vk == 0x4C
    assert mods != 0


def test_lost_focus_label_records_press(cfg, calibration):
    started = datetime(2026, 12, 31, 9, 0, tzinfo=zone())
    recorder = SessionRecorder(cfg, "label-1", started, calibration)
    recorder.set_video(None, start_t=0.0)
    recorder.add_observation(obs(0.0))
    recorder.add_observation(obs(12.0, yaw=40.0, gaze_x=0.6))
    label = recorder.add_lost_focus(12.0)
    assert label is not None
    assert label["type"] == "lost_focus"
    assert label["t"].endswith("-06:00") or label["t"].endswith("-05:00")
    assert label["video_offset_seconds"] == 12.0
    assert label["state_at_press"] == recorder.last_state
    session = recorder.finish(started, 12.0)
    validate_session(session)
    assert session["labels"][0]["type"] == "lost_focus"


def test_lost_focus_debounce_ignores_presses_within_3_seconds(cfg, calibration):
    started = datetime(2026, 12, 31, 9, 0, tzinfo=zone())
    recorder = SessionRecorder(cfg, "label-2", started, calibration)
    recorder.add_observation(obs(1.0))
    first = recorder.add_lost_focus(10.0)
    blocked = recorder.add_lost_focus(12.5)
    later = recorder.add_lost_focus(13.1)
    assert first is not None
    assert blocked is None
    assert later is not None
    assert len(recorder.labels) == 2


def test_marker_accepts_only_after_debounce_window():
    marker = LostFocusMarker(3.0)
    assert marker.accept(0.0) is True
    assert marker.accept(2.9) is False
    assert marker.accept(3.0) is True
