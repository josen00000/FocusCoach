"""Guided demo session so Josen can check the detector against real actions."""

from __future__ import annotations

import time
from typing import Any

from focuscam.detect import models_ready
from focuscam.pipeline import SessionController
from focuscam.selftest import run_self_test


STEPS = (
    (8, "Look at the center of the screen and stay still."),
    (8, "Look away from the screen, as if reading notes beside the keyboard."),
    (8, "Look back at the screen."),
    (8, "Hold your phone up in view of the camera."),
    (6, "Put the phone down and look at the screen."),
    (10, "Stand up and leave the chair so the camera sees an empty desk."),
    (8, "Sit back down and look at the screen."),
    (6, "Close your eyes for a few seconds."),
    (6, "Open your eyes and look at the screen."),
    (6, "Press Ctrl+Shift+L once to mark a lost-focus moment."),
)


def run_demo(cfg: dict[str, Any], headless: bool = False) -> int:
    if headless or not models_ready(cfg):
        print("Running the demo in synthetic mode because the webcam path is unavailable.")
        return run_self_test()

    print("FocusCam demo session")
    print("The camera turns on only for this demo. Follow each prompt.")
    controller = SessionController(cfg, status_cb=lambda status: print(f"  [{status.get('phase')}] {status.get('state')} {status.get('message')}"))
    controller.start(session_id="demo-session", planned_minutes=5, source="demo")
    try:
        # Give calibration a moment, then walk through the script.
        time.sleep(float(cfg.get("calibration_seconds", 5)) + 1.0)
        for seconds, prompt in STEPS:
            print(f"\n>>> {prompt}")
            remaining = seconds
            while remaining > 0 and controller.running:
                time.sleep(1)
                remaining -= 1
        print("\nStopping demo...")
    finally:
        controller.stop()

    from focuscam.output import load_document

    document = load_document(cfg["output_path"])
    if not document["sessions"]:
        print("No session was written.")
        return 1
    session = document["sessions"][-1]
    print("\nDetected timeline:")
    for item in session["timeline"]:
        print(f"  {item['start']} -> {item['end']}  {item['state']}")
    video = session.get("video")
    if video:
        print(
            f"\nSession video: {video['file']} "
            f"({video['width']}x{video['height']} {video['fps']} fps, codec {video['codec']})"
        )
    else:
        print("\nSession video: none")
    lost = [item for item in session.get("labels", []) if item.get("type") == "lost_focus"]
    print(f"Lost-focus presses: {len(lost)}")
    print("\nIf a step was missed, check lighting, camera angle, and the known limits in the README.")
    return 0
