"""Shared names and defaults."""

from __future__ import annotations

PRESENCE_STATES = (
    "present",
    "away_from_desk",
)

# Kept so leftover clip helpers still import a state list.
STATES = PRESENCE_STATES

CLIP_TRIGGER_STATES = ("away_from_desk",)

LABEL_TYPES = ("focus_start", "slipped", "back_to_focus")
LABEL_SOURCES = ("session_start", "jarvis", "hotkey")

FORBIDDEN_WRITE_NAMES = frozenset(
    {
        "focus-sessions.json",
        "habit-checkins.json",
        "habit-status.js",
        "focus-active.json",
        "focus-marks.jsonl",
    }
)

FACE_MODEL_NAME = "face_landmarker.task"
OBJECT_MODEL_NAME = "efficientdet_lite2.tflite"
POSE_MODEL_NAME = "pose_landmarker_lite.task"
HAND_MODEL_NAME = "hand_landmarker.task"
YOLO_MODEL_NAME = "yolo11n.pt"

FACE_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "face_landmarker/face_landmarker/float16/1/face_landmarker.task"
)
OBJECT_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "object_detector/efficientdet_lite2/float32/1/efficientdet_lite2.tflite"
)
POSE_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task"
)
HAND_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
)
YOLO_MODEL_URL = (
    "https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt"
)
