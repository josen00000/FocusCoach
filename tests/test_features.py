from __future__ import annotations

from datetime import datetime

from focuscam.recorder import SessionRecorder
from focuscam.timeutil import zone
from tests.conftest import obs


def test_raw_window_features_from_synthetic_observations(cfg):
    started = datetime(2026, 12, 31, 9, 0, tzinfo=zone())
    recorder = SessionRecorder(cfg, "feat-1", started)
    t = 0.0
    while t <= 30.0:
        blink = 0.9 if abs(t - 5.0) < 0.15 or abs(t - 15.0) < 0.15 else 0.05
        recorder.add_observation(obs(t, yaw=4.0, blink_score=blink, motion_energy=2.5, phone_visible=t > 20))
        t += 0.2
    recorder.finish(started, 30.0)
    assert recorder.window_rows
    first = recorder.window_rows[0]
    assert first["window_seconds"] == 10
    assert first["yaw_mean"] == 4.0
    assert first["blink_count"] is not None
    assert first["motion_energy_mean"] == 2.5
    assert first["face_present_fraction"] == 1.0
    assert "seconds_per_state" not in first


def test_missing_raw_features_are_null_not_zero(cfg):
    started = datetime(2026, 12, 31, 9, 0, tzinfo=zone())
    recorder = SessionRecorder(cfg, "feat-missing", started)
    for t in range(0, 60):
        recorder.add_observation(
            obs(
                t / 5,
                face_present=False,
                person_present=True,
                yaw=None,
                pitch=None,
                roll=None,
                gaze_x=None,
                gaze_y=None,
                blink_score=None,
                motion_energy=None,
            )
        )
    recorder.finish(started, 12.0)
    assert recorder.window_rows
    for window in recorder.window_rows:
        assert window["yaw_mean"] is None
        assert window["blink_count"] is None
        assert window["motion_energy_mean"] is None
