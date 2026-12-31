from __future__ import annotations

from datetime import datetime

from focuscam.calibrate import Calibrator
from focuscam.timeutil import zone
from tests.conftest import obs


def test_calibration_saves_median_angles_only():
    calibrator = Calibrator(5.0, "America/Chicago")
    calibrator.start(0.0)
    for t, yaw in ((0.0, 1.0), (1.0, 3.0), (2.0, 2.0), (3.0, 2.5), (4.0, 1.5)):
        calibrator.add(obs(t, yaw=yaw, pitch=-4.0, gaze_x=0.1, gaze_y=-0.2))
    assert calibrator.done(5.0)
    result = calibrator.result(datetime(2026, 12, 31, 9, 0, tzinfo=zone()))
    payload = result.as_dict()
    assert payload["yaw"] == 2.0
    assert payload["pitch"] == -4.0
    assert set(payload) == {"yaw", "pitch", "roll", "gaze_x", "gaze_y", "calibrated_at"}
