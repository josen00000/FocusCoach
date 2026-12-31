"""Shared names and defaults."""

from __future__ import annotations

STATES = (
    "focused_on_screen",
    "looking_away",
    "phone_visible",
    "away_from_desk",
    "eyes_closed",
    "unknown",
)

CLIP_TRIGGER_STATES = ("looking_away", "phone_visible", "away_from_desk")

FORBIDDEN_WRITE_NAMES = frozenset(
    {
        "focus-sessions.json",
        "habit-checkins.json",
        "habit-status.js",
    }
)

FACE_MODEL_NAME = "face_landmarker.task"
OBJECT_MODEL_NAME = "efficientdet_lite2.tflite"
YOLO_MODEL_NAME = "yolo11n.pt"

FACE_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "face_landmarker/face_landmarker/float16/1/face_landmarker.task"
)
OBJECT_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "object_detector/efficientdet_lite2/float32/1/efficientdet_lite2.tflite"
)
YOLO_MODEL_URL = (
    "https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt"
)
