from __future__ import annotations

from copy import deepcopy

import pytest

from focuscam.config import load_config
from focuscam.types import Observation


@pytest.fixture
def cfg():
    config = load_config()
    config = deepcopy(config)
    config["away_hold_seconds"] = 7.0
    config["present_hold_seconds"] = 2.5
    config["label_debounce_seconds"] = 3
    config["feature_window_seconds"] = 10
    return config


@pytest.fixture
def calibration():
    return None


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
