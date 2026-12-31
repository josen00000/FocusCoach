from __future__ import annotations

from focuscam.states import StateSmoother, classify_raw
from tests.conftest import obs


def _run(cfg, calibration, samples):
    smoother = StateSmoother(cfg)
    states = []
    for sample in samples:
        states.append(smoother.update(sample, calibration))
    smoother.finish(samples[-1].t)
    return states, smoother


def test_short_blink_does_not_become_eyes_closed(cfg, calibration):
    samples = [obs(t / 5) for t in range(0, 30)]
    samples[10] = obs(2.0, blink_score=0.95)
    samples[11] = obs(2.2, blink_score=0.95)
    states, smoother = _run(cfg, calibration, samples)
    assert "eyes_closed" not in states
    assert smoother.current == "focused_on_screen"


def test_looking_away_requires_hold(cfg, calibration):
    samples = [obs(t / 5) for t in range(0, 20)]
    samples.extend(obs(4.0 + t / 5, yaw=40.0) for t in range(0, 8))
    states, _ = _run(cfg, calibration, samples)
    # 1.6 s of looking away is shorter than the 2.5 s hold.
    assert states[-1] == "focused_on_screen"

    samples.extend(obs(5.6 + t / 5, yaw=40.0) for t in range(0, 20))
    states, smoother = _run(cfg, calibration, samples)
    assert smoother.current == "looking_away"


def test_missing_face_with_person_is_looking_away(cfg, calibration):
    raw = classify_raw(
        obs(1.0, face_present=False, person_present=True, yaw=None, pitch=None, gaze_x=None, gaze_y=None),
        calibration,
        cfg,
        eyes_closed_for=0.0,
    )
    assert raw == "looking_away"


def test_away_from_desk_needs_no_face_and_no_person(cfg, calibration):
    samples = [obs(t / 5) for t in range(0, 20)]
    # 4 seconds empty is shorter than the 7 s away hold.
    samples.extend(
        obs(4.0 + t / 5, face_present=False, person_present=False, yaw=None, pitch=None, gaze_x=None, gaze_y=None, blink_score=None)
        for t in range(0, 20)
    )
    _, smoother = _run(cfg, calibration, samples)
    assert smoother.current == "focused_on_screen"

    samples.extend(
        obs(8.0 + t / 5, face_present=False, person_present=False, yaw=None, pitch=None, gaze_x=None, gaze_y=None, blink_score=None)
        for t in range(0, 40)
    )
    _, smoother = _run(cfg, calibration, samples)
    assert smoother.current == "away_from_desk"


def test_phone_visible_after_hold(cfg, calibration):
    samples = [obs(t / 5) for t in range(0, 20)]
    samples.extend(obs(4.0 + t / 5, phone_visible=True) for t in range(0, 20))
    _, smoother = _run(cfg, calibration, samples)
    assert smoother.current == "phone_visible"


def test_flicker_does_not_switch_state(cfg, calibration):
    samples = [obs(t / 5) for t in range(0, 20)]
    t = 4.0
    for _ in range(40):
        samples.append(obs(t))
        t += 0.2
        samples.append(obs(t, yaw=40.0))
        t += 0.2
    _, smoother = _run(cfg, calibration, samples)
    assert smoother.current == "focused_on_screen"
