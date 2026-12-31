"""Headless self-test using synthetic frames and detector outputs."""

from __future__ import annotations

import json
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from focuscam.camera import synthetic_frame
from focuscam.config import load_config
from focuscam.detect import models_ready
from focuscam.output import append_session, load_document, validate_document
from focuscam.recorder import replay_observations
from focuscam.timeutil import zone
from focuscam.types import Calibration, Observation


def focused(**overrides: Any) -> Observation:
    payload = dict(
        t=0.0,
        camera_ok=True,
        face_present=True,
        person_present=True,
        phone_visible=False,
        yaw=1.0,
        pitch=-2.0,
        roll=0.0,
        gaze_x=0.02,
        gaze_y=-0.01,
        blink_score=0.1,
        motion_energy=1.2,
    )
    payload.update(overrides)
    return Observation(**payload)


def build_synthetic_session(cfg: dict[str, Any]) -> list[Observation]:
    observations: list[Observation] = []
    t = 0.0
    step = 0.2

    def add_span(seconds: float, **kwargs: Any) -> None:
        nonlocal t
        end = t + seconds
        while t < end - 1e-9:
            observations.append(focused(t=t, **kwargs))
            t += step

    add_span(8.0)
    add_span(0.4, blink_score=0.9)  # short blink, should stay focused
    add_span(6.0)
    add_span(8.0, yaw=40.0, gaze_x=0.6)  # looking away, shorter than clip threshold
    add_span(6.0)
    add_span(24.0, yaw=42.0, gaze_x=0.7)  # looking away long enough for a clip
    add_span(6.0)
    add_span(8.0, phone_visible=True)
    add_span(6.0)
    add_span(12.0, face_present=False, person_present=False, yaw=None, pitch=None, roll=None, gaze_x=None, gaze_y=None, blink_score=None)
    add_span(6.0)
    add_span(8.0, blink_score=0.95)
    add_span(4.0)
    return observations


def run_synthetic_pipeline(cfg: dict[str, Any], output_path: Path) -> dict[str, Any]:
    started = datetime(2026, 12, 31, 9, 0, 0, tzinfo=zone(cfg.get("timezone", "America/Chicago")))
    calibration = Calibration(yaw=1.0, pitch=-2.0, roll=0.0, gaze_x=0.02, gaze_y=-0.01, calibrated_at=started.isoformat())
    session = replay_observations(
        cfg,
        build_synthetic_session(cfg),
        session_id="selftest-session",
        started_at=started,
        calibration=calibration,
    )
    session.setdefault("video", None)
    append_session(output_path, session)
    document = load_document(output_path)
    validate_document(document)
    return session


def maybe_run_models(cfg: dict[str, Any]) -> str:
    if not models_ready(cfg):
        return "models not downloaded; skipped live detector smoke test"
    from focuscam.detect import DetectorBundle

    bundle = DetectorBundle(cfg)
    try:
        frame = synthetic_frame()
        obs = bundle.observe(
            frame,
            t=0.0,
            timestamp_ms=0,
            run_face=True,
            run_objects=True,
            motion_energy=None,
            previous=None,
        )
        return (
            "live detectors ran on a synthetic frame: "
            f"face_present={obs.face_present}, person_present={obs.person_present}, "
            f"phone_visible={obs.phone_visible}"
        )
    finally:
        bundle.close()


def run_self_test(config_path: str | None = None, video_path: str | None = None) -> int:
    cfg = load_config(config_path)
    print("FocusCam self-test")
    with tempfile.TemporaryDirectory() as tmp:
        output_path = Path(tmp) / "focus-vision.json"
        session = run_synthetic_pipeline(cfg, output_path)
        states = [item["state"] for item in session["timeline"]]
        print("Synthetic timeline:")
        for item in session["timeline"]:
            print(f"  {item['start']} -> {item['end']}  {item['state']}")
        expected = {"looking_away", "phone_visible", "away_from_desk", "eyes_closed", "focused_on_screen"}
        missing = expected - set(states)
        if missing:
            print(f"FAILED: timeline missing states {sorted(missing)}")
            return 1
        if not session["windows"]:
            print("FAILED: no time-window features were written")
            return 1
        print(f"Windows written: {len(session['windows'])}")
        print(f"Lost-focus markers: {len(session['clips'])}")
        print(f"Video field: {session.get('video')}")
        print(f"Wrote {output_path}")

        if video_path:
            from focuscam.camera import FrameSource

            source = FrameSource(video_path)
            frames = 0
            try:
                while frames < 15:
                    frame = source.read()
                    if frame is None:
                        break
                    frames += 1
            finally:
                source.close()
            print(f"Read {frames} frames from {video_path}")

        print(maybe_run_models(cfg))
        print("Self-test passed")
        return 0
