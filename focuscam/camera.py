"""Webcam capture and simple motion energy."""

from __future__ import annotations

import sys
from typing import Any

import numpy as np


class Camera:
    def __init__(
        self,
        index: int = 0,
        width: int | None = None,
        height: int | None = None,
        fps: float | None = None,
    ):
        import cv2

        self._cv2 = cv2
        if sys.platform == "win32":
            self._cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
        else:
            self._cap = cv2.VideoCapture(index)
        if not self._cap.isOpened():
            raise RuntimeError(f"Could not open camera index {index}")
        self.requested_width = int(width) if width else None
        self.requested_height = int(height) if height else None
        if self.requested_width:
            self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.requested_width)
        if self.requested_height:
            self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.requested_height)
        if fps:
            self._cap.set(cv2.CAP_PROP_FPS, float(fps))
        self.frame_width = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        self.frame_height = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        self._prev_gray: np.ndarray | None = None

    def read(self) -> np.ndarray | None:
        ok, frame = self._cap.read()
        if not ok or frame is None:
            return None
        self.frame_height, self.frame_width = frame.shape[:2]
        return frame

    def size_fallback_note(self) -> str | None:
        if not self.requested_width or not self.requested_height:
            return None
        if self.frame_width == self.requested_width and self.frame_height == self.requested_height:
            return None
        if self.frame_width <= 0 or self.frame_height <= 0:
            return None
        return (
            f"camera could not provide {self.requested_width}x{self.requested_height}; "
            f"recording at native {self.frame_width}x{self.frame_height}"
        )

    def motion_energy(self, frame: np.ndarray) -> float | None:
        gray = self._cv2.cvtColor(frame, self._cv2.COLOR_BGR2GRAY)
        small = self._cv2.resize(gray, (160, 90))
        if self._prev_gray is None:
            self._prev_gray = small
            return None
        delta = self._cv2.absdiff(small, self._prev_gray)
        self._prev_gray = small
        return float(np.mean(delta))

    def close(self) -> None:
        self._cap.release()
        self._prev_gray = None


class FrameSource:
    """Read frames from a video file for self-test and demos."""

    def __init__(self, path: str):
        import cv2

        self._cv2 = cv2
        self._cap = cv2.VideoCapture(path)
        if not self._cap.isOpened():
            raise RuntimeError(f"Could not open video {path}")
        self._prev_gray: np.ndarray | None = None

    def read(self) -> np.ndarray | None:
        ok, frame = self._cap.read()
        if not ok or frame is None:
            return None
        return frame

    def motion_energy(self, frame: np.ndarray) -> float | None:
        gray = self._cv2.cvtColor(frame, self._cv2.COLOR_BGR2GRAY)
        small = self._cv2.resize(gray, (160, 90))
        if self._prev_gray is None:
            self._prev_gray = small
            return None
        delta = self._cv2.absdiff(small, self._prev_gray)
        self._prev_gray = small
        return float(np.mean(delta))

    def close(self) -> None:
        self._cap.release()


def synthetic_frame(width: int = 640, height: int = 360, shade: int = 40) -> np.ndarray:
    frame = np.full((height, width, 3), shade, dtype=np.uint8)
    return frame
