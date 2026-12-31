"""Guided demo session for presence detection and labels."""

from __future__ import annotations

import time
from typing import Any

from focuscam.detect import models_ready
from focuscam.pipeline import SessionController
from focuscam.selftest import run_self_test


STEPS = (
    (6, "Sit at the desk. Session start already counts as focus start."),
    (10, "Stand up and leave the chair so the camera sees an empty desk."),
    (8, "Come back and sit down."),
    (6, "Press Ctrl+Shift+L once to mark a slip."),
    (6, "Press Ctrl+Shift+B once to mark back to focus."),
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
        for seconds, prompt in STEPS:
            print(f"\n>>> {prompt}")
            remaining = seconds
            while remaining > 0 and controller.running:
                time.sleep(1)
                remaining -= 1
            if "Ctrl+Shift+L" in prompt:
                controller.mark_slipped()
            if "Ctrl+Shift+B" in prompt:
                controller.mark_back_to_focus()
        print("\nStopping demo...")
    finally:
        controller.stop()

    from focuscam.output import load_document

    document = load_document(cfg["output_path"])
    if not document["sessions"]:
        print("No session was written.")
        return 1
    session = document["sessions"][-1]
    print("\nPresence timeline:")
    for item in session["presence"]:
        print(f"  {item['start']} -> {item['end']}  {item['state']}")
    print("\nLabels:")
    for item in session.get("labels", []):
        print(f"  {item['t']}  {item['type']}  source={item.get('source')}  video_offset={item['video_offset_seconds']}")
    video = session.get("video")
    if video:
        print(
            f"\nSession video: {video['file']} "
            f"({video['width']}x{video['height']} {video['fps']} fps, codec {video['codec']})"
        )
    else:
        print("\nSession video: none")
    print(f"ActivityWatch: {session.get('aw_status')}")
    print("\nIf a step was missed, check lighting, camera angle, and the known limits in the README.")
    return 0
