"""Headless self-test using synthetic frames and detector outputs."""

from __future__ import annotations

import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from focuscam.camera import synthetic_frame
from focuscam.config import load_config
from focuscam.detect import models_ready
from focuscam.features import write_features_jsonl
from focuscam.output import append_session, load_document, validate_document
from focuscam.recorder import SessionRecorder
from focuscam.timeutil import add_seconds, zone
from focuscam.types import Observation


def present(**overrides: Any) -> Observation:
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
        mouth_open=0.05,
        smile=0.1,
        brow_raise=0.08,
        brow_furrow=0.04,
        pose_lean=2.0,
        shoulder_x=0.50,
        shoulder_y=0.40,
        hand_near_face=False,
        hand_activity=0.01,
        motion_energy=1.2,
    )
    payload.update(overrides)
    return Observation(**payload)


def build_synthetic_session(cfg: dict[str, Any]) -> list[Observation]:
    del cfg
    observations: list[Observation] = []
    t = 0.0
    step = 0.2

    def add_span(seconds: float, **kwargs: Any) -> None:
        nonlocal t
        end = t + seconds
        while t < end - 1e-9:
            observations.append(present(t=t, **kwargs))
            t += step

    add_span(12.0)
    add_span(4.0, face_present=False, person_present=False, yaw=None, pitch=None, roll=None, gaze_x=None, gaze_y=None, blink_score=None)
    add_span(12.0, face_present=False, person_present=False, yaw=None, pitch=None, roll=None, gaze_x=None, gaze_y=None, blink_score=None)
    add_span(10.0)
    add_span(8.0, phone_visible=True)
    add_span(6.0)
    return observations


def run_synthetic_pipeline(cfg: dict[str, Any], output_path: Path) -> dict[str, Any]:
    started = datetime(2026, 12, 31, 9, 0, 0, tzinfo=zone(cfg.get("timezone", "America/Chicago")))
    recorder = SessionRecorder(cfg, "selftest-session", started)
    observations = build_synthetic_session(cfg)
    for obs in observations:
        recorder.add_observation(obs)
    recorder.add_label(40.0, "slipped", source="hotkey")
    recorder.add_label(48.0, "back_to_focus", source="hotkey")
    ended = add_seconds(started, observations[-1].t)
    session = recorder.finish(ended, observations[-1].t)
    session["video"] = None
    session["aw_status"] = "unreachable"
    features_file = output_path.parent / "selftest-session.features.jsonl"
    write_features_jsonl(features_file, recorder.window_rows)
    session["_features_file"] = str(features_file)
    session["_feature_count"] = len(recorder.window_rows)
    public = {key: value for key, value in session.items() if not key.startswith("_")}
    append_session(output_path, public)
    document = load_document(output_path)
    validate_document(document)
    session["presence"] = public["presence"]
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
            run_pose=True,
            run_hands=True,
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
        states = [item["state"] for item in session["presence"]]
        print("Presence timeline:")
        for item in session["presence"]:
            print(f"  {item['start']} -> {item['end']}  {item['state']}")
        expected = {"present", "away_from_desk"}
        missing = expected - set(states)
        if missing:
            print(f"FAILED: presence timeline missing states {sorted(missing)}")
            return 1
        if session.get("_feature_count", 0) <= 0:
            print("FAILED: no time-window features were written")
            return 1
        print(f"Feature windows written: {session['_feature_count']}")
        print(f"Labels: {[item['type'] for item in session['labels']]}")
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
