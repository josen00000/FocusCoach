from __future__ import annotations

from datetime import datetime

from focuscam.recorder import replay_observations
from focuscam.timeutil import zone
from tests.conftest import obs


def test_window_features_from_synthetic_observations(cfg, calibration):
    samples = []
    t = 0.0
    while t <= 30.0:
        yaw = 0.0 if int(t) % 2 == 0 else 4.0
        blink = 0.9 if abs(t - 5.0) < 0.15 or abs(t - 15.0) < 0.15 else 0.05
        gaze_x = 0.0 if t < 10 else 0.4
        samples.append(obs(t, yaw=yaw, blink_score=blink, gaze_x=gaze_x, motion_energy=2.5))
        t += 0.2
    started = datetime(2026, 12, 31, 9, 0, tzinfo=zone())
    session = replay_observations(cfg, samples, "feat-1", started, calibration)
    tens = [window for window in session["windows"] if window["window_seconds"] == 10]
    thirties = [window for window in session["windows"] if window["window_seconds"] == 30]
    assert tens
    assert thirties
    first = tens[0]
    assert first["head_movement_rate"] is not None
    assert first["blink_rate"] is not None
    assert first["gaze_jump_count"] is not None
    assert first["fidget_motion_energy"] == 2.5
    assert first["seconds_per_state"] is not None
    assert "focused_on_screen" in first["seconds_per_state"]


def test_missing_window_features_are_null_not_zero(cfg, calibration):
    samples = [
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
        for t in range(0, 60)
    ]
    started = datetime(2026, 12, 31, 9, 0, tzinfo=zone())
    session = replay_observations(cfg, samples, "feat-missing", started, calibration)
    assert session["windows"]
    for window in session["windows"]:
        assert window["head_movement_rate"] is None
        assert window["blink_rate"] is None
        assert window["gaze_jump_count"] is None
        assert window["fidget_motion_energy"] is None
