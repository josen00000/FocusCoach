"""MediaPipe face and object detection on CPU."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np

from focuscam.constants import FACE_MODEL_NAME, OBJECT_MODEL_NAME
from focuscam.types import Observation


def _blendshape_map(categories: Any) -> dict[str, float]:
    scores: dict[str, float] = {}
    if categories is None:
        return scores
    items = categories
    if hasattr(categories, "categories"):
        items = categories.categories
    for item in items:
        name = getattr(item, "category_name", None) or getattr(item, "categoryName", None)
        score = getattr(item, "score", None)
        if name is not None and score is not None:
            scores[str(name)] = float(score)
    return scores


def _matrix_to_numpy(matrix: Any) -> np.ndarray | None:
    if matrix is None:
        return None
    if isinstance(matrix, np.ndarray):
        array = matrix
    elif hasattr(matrix, "numpy"):
        array = np.array(matrix.numpy())
    else:
        try:
            array = np.array(matrix, dtype=float)
        except (TypeError, ValueError):
            return None
    array = np.squeeze(array)
    if array.shape == (16,):
        array = array.reshape(4, 4)
    if array.shape != (4, 4):
        return None
    return array.astype(float)


def yaw_pitch_roll_from_matrix(matrix: np.ndarray) -> tuple[float, float, float]:
    rotation = matrix[:3, :3]
    sy = math.sqrt(rotation[0, 0] ** 2 + rotation[1, 0] ** 2)
    if sy > 1e-6:
        pitch = math.degrees(math.atan2(-rotation[2, 0], sy))
        yaw = math.degrees(math.atan2(rotation[1, 0], rotation[0, 0]))
        roll = math.degrees(math.atan2(rotation[2, 1], rotation[2, 2]))
    else:
        pitch = math.degrees(math.atan2(-rotation[2, 0], sy))
        yaw = math.degrees(math.atan2(-rotation[0, 1], rotation[1, 1]))
        roll = 0.0
    return yaw, pitch, roll


def gaze_from_blendshapes(scores: dict[str, float]) -> tuple[float | None, float | None]:
    needed = (
        "eyeLookOutLeft",
        "eyeLookInLeft",
        "eyeLookOutRight",
        "eyeLookInRight",
        "eyeLookUpLeft",
        "eyeLookUpRight",
        "eyeLookDownLeft",
        "eyeLookDownRight",
    )
    if not all(name in scores for name in needed):
        return None, None
    look_left = (scores["eyeLookOutLeft"] + scores["eyeLookInRight"]) / 2.0
    look_right = (scores["eyeLookInLeft"] + scores["eyeLookOutRight"]) / 2.0
    look_up = (scores["eyeLookUpLeft"] + scores["eyeLookUpRight"]) / 2.0
    look_down = (scores["eyeLookDownLeft"] + scores["eyeLookDownRight"]) / 2.0
    return look_right - look_left, look_up - look_down


def blink_from_blendshapes(scores: dict[str, float]) -> float | None:
    left = scores.get("eyeBlinkLeft")
    right = scores.get("eyeBlinkRight")
    if left is None and right is None:
        return None
    values = [value for value in (left, right) if value is not None]
    return sum(values) / len(values)


class FaceDetector:
    def __init__(self, model_path: str | Path):
        import mediapipe as mp

        self._mp = mp
        options = mp.tasks.vision.FaceLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(
                model_asset_path=str(model_path),
                delegate=mp.tasks.BaseOptions.Delegate.CPU,
            ),
            running_mode=mp.tasks.vision.RunningMode.VIDEO,
            num_faces=1,
            output_face_blendshapes=True,
            output_facial_transformation_matrixes=True,
        )
        self._landmarker = mp.tasks.vision.FaceLandmarker.create_from_options(options)

    def close(self) -> None:
        self._landmarker.close()

    def detect(self, rgb_frame: np.ndarray, timestamp_ms: int) -> dict[str, Any]:
        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb_frame)
        result = self._landmarker.detect_for_video(image, timestamp_ms)
        if not result.face_landmarks:
            return {
                "face_present": False,
                "yaw": None,
                "pitch": None,
                "roll": None,
                "gaze_x": None,
                "gaze_y": None,
                "blink_score": None,
            }
        scores = {}
        if result.face_blendshapes:
            scores = _blendshape_map(result.face_blendshapes[0])
        yaw = pitch = roll = None
        if result.facial_transformation_matrixes:
            matrix = _matrix_to_numpy(result.facial_transformation_matrixes[0])
            if matrix is not None:
                yaw, pitch, roll = yaw_pitch_roll_from_matrix(matrix)
        gaze_x, gaze_y = gaze_from_blendshapes(scores)
        return {
            "face_present": True,
            "yaw": yaw,
            "pitch": pitch,
            "roll": roll,
            "gaze_x": gaze_x,
            "gaze_y": gaze_y,
            "blink_score": blink_from_blendshapes(scores),
        }


class ObjectDetector:
    def __init__(self, model_path: str | Path, score_threshold: float):
        import mediapipe as mp

        self._mp = mp
        options = mp.tasks.vision.ObjectDetectorOptions(
            base_options=mp.tasks.BaseOptions(
                model_asset_path=str(model_path),
                delegate=mp.tasks.BaseOptions.Delegate.CPU,
            ),
            running_mode=mp.tasks.vision.RunningMode.VIDEO,
            score_threshold=score_threshold,
            max_results=10,
            category_allowlist=["person", "cell phone"],
        )
        self._detector = mp.tasks.vision.ObjectDetector.create_from_options(options)

    def close(self) -> None:
        self._detector.close()

    def detect(self, rgb_frame: np.ndarray, timestamp_ms: int) -> dict[str, bool]:
        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb_frame)
        result = self._detector.detect_for_video(image, timestamp_ms)
        person = False
        phone = False
        for detection in result.detections:
            if not detection.categories:
                continue
            name = detection.categories[0].category_name
            if name == "person":
                person = True
            elif name == "cell phone":
                phone = True
        return {"person_present": person, "phone_visible": phone}


class DetectorBundle:
    def __init__(self, cfg: dict[str, Any]):
        models_dir = Path(cfg["models_dir"])
        backend = str(cfg.get("detector_backend", "mediapipe")).lower()
        self.face = FaceDetector(models_dir / FACE_MODEL_NAME)
        if backend == "yolo":
            from focuscam.yolo_backend import YoloObjectDetector

            self.objects = YoloObjectDetector(
                models_dir / "yolo11n.pt",
                person_threshold=float(cfg["person_score_threshold"]),
                phone_threshold=float(cfg["phone_score_threshold"]),
            )
        else:
            threshold = min(
                float(cfg["person_score_threshold"]),
                float(cfg["phone_score_threshold"]),
            )
            self.objects = ObjectDetector(models_dir / OBJECT_MODEL_NAME, threshold)
        self._last_objects = {"person_present": None, "phone_visible": None}

    def close(self) -> None:
        self.face.close()
        self.objects.close()

    def observe(
        self,
        bgr_frame: np.ndarray,
        t: float,
        timestamp_ms: int,
        run_face: bool,
        run_objects: bool,
        motion_energy: float | None,
        previous: Observation | None,
    ) -> Observation:
        rgb = bgr_frame[:, :, ::-1].copy()
        face = {
            "face_present": previous.face_present if previous else False,
            "yaw": previous.yaw if previous else None,
            "pitch": previous.pitch if previous else None,
            "roll": previous.roll if previous else None,
            "gaze_x": previous.gaze_x if previous else None,
            "gaze_y": previous.gaze_y if previous else None,
            "blink_score": previous.blink_score if previous else None,
        }
        if run_face:
            face = self.face.detect(rgb, timestamp_ms)
        if run_objects:
            self._last_objects = self.objects.detect(rgb, timestamp_ms)
        return Observation(
            t=t,
            camera_ok=True,
            face_present=bool(face["face_present"]),
            person_present=self._last_objects["person_present"],
            phone_visible=self._last_objects["phone_visible"],
            yaw=face["yaw"],
            pitch=face["pitch"],
            roll=face["roll"],
            gaze_x=face["gaze_x"],
            gaze_y=face["gaze_y"],
            blink_score=face["blink_score"],
            motion_energy=motion_energy,
        )


def models_ready(cfg: dict[str, Any]) -> bool:
    models_dir = Path(cfg["models_dir"])
    face_ok = (models_dir / FACE_MODEL_NAME).exists()
    backend = str(cfg.get("detector_backend", "mediapipe")).lower()
    if backend == "yolo":
        return face_ok and (models_dir / "yolo11n.pt").exists()
    return face_ok and (models_dir / OBJECT_MODEL_NAME).exists()
