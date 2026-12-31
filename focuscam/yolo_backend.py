"""Optional YOLO11n person and phone detector.

Ultralytics YOLO is licensed under AGPL-3.0. Leave detector_backend as
"mediapipe" unless you have reviewed that license.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import numpy as np


class YoloObjectDetector:
    def __init__(self, model_path: str | Path, person_threshold: float, phone_threshold: float):
        os.environ.setdefault("YOLO_OFFLINE", "true")
        from ultralytics import YOLO, settings

        settings.update({"sync": False})
        self.person_threshold = person_threshold
        self.phone_threshold = phone_threshold
        self._model = YOLO(str(model_path))

    def close(self) -> None:
        return None

    def detect(self, rgb_frame: np.ndarray, timestamp_ms: int) -> dict[str, bool]:
        del timestamp_ms
        results = self._model.predict(
            source=rgb_frame,
            verbose=False,
            device="cpu",
            conf=min(self.person_threshold, self.phone_threshold),
        )
        person = False
        phone = False
        if not results:
            return {"person_present": False, "phone_visible": False}
        result = results[0]
        names = result.names or {}
        if result.boxes is None:
            return {"person_present": False, "phone_visible": False}
        for box in result.boxes:
            cls_id = int(box.cls[0])
            score = float(box.conf[0])
            label = str(names.get(cls_id, cls_id))
            if label == "person" and score >= self.person_threshold:
                person = True
            elif label in {"cell phone", "cellphone"} and score >= self.phone_threshold:
                phone = True
        return {"person_present": person, "phone_visible": phone}
