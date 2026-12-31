from __future__ import annotations

from copy import deepcopy

import pytest

from focuscam.config import load_config
from focuscam.types import Calibration, Observation


@pytest.fixture
def cfg():
    config = load_config()
    config = deepcopy(config)
    config["state_hold_seconds"] = 2.5
    config["away_hold_seconds"] = 7.0
    config["blink_ignore_seconds"] = 1.0
    config["looking_away_clip_min_seconds"] = 20
    config["clip_before_seconds"] = 10
    config["clip_after_seconds"] = 20
    config["save_clips"] = False
    config["lost_focus_debounce_seconds"] = 3
    return config


@pytest.fixture
def calibration():
    return Calibration(yaw=0.0, pitch=0.0, roll=0.0, gaze_x=0.0, gaze_y=0.0, calibrated_at="2026-12-31T09:00:00.000-06:00")


def obs(t: float, **kwargs) -> Observation:
    payload = dict(
        t=t,
        camera_ok=True,
        face_present=True,
        person_present=True,
        phone_visible=False,
        yaw=0.0,
        pitch=0.0,
        roll=0.0,
        gaze_x=0.0,
        gaze_y=0.0,
        blink_score=0.05,
        motion_energy=1.0,
    )
    payload.update(kwargs)
    return Observation(**payload)
