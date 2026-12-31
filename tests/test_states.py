from __future__ import annotations

from focuscam.states import PresenceSmoother, classify_presence
from tests.conftest import obs


def _run(cfg, samples):
    smoother = PresenceSmoother(cfg)
    states = []
    for sample in samples:
        states.append(smoother.update(sample))
    smoother.finish(samples[-1].t)
    return states, smoother


def test_face_or_person_is_present(cfg):
    assert classify_presence(obs(1.0, face_present=True, person_present=False)) == "present"
    assert classify_presence(obs(1.0, face_present=False, person_present=True)) == "present"
    assert classify_presence(obs(1.0, face_present=False, person_present=False)) == "away_from_desk"


def test_away_from_desk_needs_hold(cfg):
    samples = [obs(t / 5) for t in range(0, 20)]
    samples.extend(
        obs(4.0 + t / 5, face_present=False, person_present=False, yaw=None, pitch=None, gaze_x=None, gaze_y=None, blink_score=None)
        for t in range(0, 20)
    )
    _, smoother = _run(cfg, samples)
    assert smoother.current == "present"

    samples.extend(
        obs(8.0 + t / 5, face_present=False, person_present=False, yaw=None, pitch=None, gaze_x=None, gaze_y=None, blink_score=None)
        for t in range(0, 40)
    )
    _, smoother = _run(cfg, samples)
    assert smoother.current == "away_from_desk"


def test_phone_does_not_change_presence(cfg):
    samples = [obs(t / 5, phone_visible=True) for t in range(0, 40)]
    _, smoother = _run(cfg, samples)
    assert smoother.current == "present"
