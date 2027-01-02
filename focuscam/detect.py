"""MediaPipe face and object detection on CPU."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np

from focuscam.constants import FACE_MODEL_NAME, HAND_MODEL_NAME, OBJECT_MODEL_NAME, POSE_MODEL_NAME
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


def _mean_scores(scores: dict[str, float], names: tuple[str, ...]) -> float | None:
    values = [scores[name] for name in names if name in scores]
    if not values:
        return None
    return sum(values) / len(values)


def mouth_brow_from_blendshapes(scores: dict[str, float]) -> dict[str, float | None]:
    return {
        "mouth_open": scores.get("jawOpen"),
        "smile": _mean_scores(scores, ("mouthSmileLeft", "mouthSmileRight")),
        "brow_raise": _mean_scores(scores, ("browInnerUp", "browOuterUpLeft", "browOuterUpRight")),
        "brow_furrow": _mean_scores(scores, ("browDownLeft", "browDownRight")),
    }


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
        empty = {
            "face_present": False,
            "yaw": None,
            "pitch": None,
            "roll": None,
            "gaze_x": None,
            "gaze_y": None,
            "blink_score": None,
            "mouth_open": None,
            "smile": None,
            "brow_raise": None,
            "brow_furrow": None,
            "face_x": None,
            "face_y": None,
        }
        if not result.face_landmarks:
            return empty
        scores = {}
        if result.face_blendshapes:
            scores = _blendshape_map(result.face_blendshapes[0])
        yaw = pitch = roll = None
        if result.facial_transformation_matrixes:
            matrix = _matrix_to_numpy(result.facial_transformation_matrixes[0])
            if matrix is not None:
                yaw, pitch, roll = yaw_pitch_roll_from_matrix(matrix)
        gaze_x, gaze_y = gaze_from_blendshapes(scores)
        mouth_brow = mouth_brow_from_blendshapes(scores)
        nose = result.face_landmarks[0][1] if len(result.face_landmarks[0]) > 1 else result.face_landmarks[0][0]
        return {
            "face_present": True,
            "yaw": yaw,
            "pitch": pitch,
            "roll": roll,
            "gaze_x": gaze_x,
            "gaze_y": gaze_y,
            "blink_score": blink_from_blendshapes(scores),
            "mouth_open": mouth_brow["mouth_open"],
            "smile": mouth_brow["smile"],
            "brow_raise": mouth_brow["brow_raise"],
            "brow_furrow": mouth_brow["brow_furrow"],
            "face_x": float(getattr(nose, "x", 0.5)),
            "face_y": float(getattr(nose, "y", 0.5)),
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


class PoseDetector:
    def __init__(self, model_path: str | Path):
        import mediapipe as mp

        self._mp = mp
        options = mp.tasks.vision.PoseLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(
                model_asset_path=str(model_path),
                delegate=mp.tasks.BaseOptions.Delegate.CPU,
            ),
            running_mode=mp.tasks.vision.RunningMode.VIDEO,
            num_poses=1,
        )
        self._landmarker = mp.tasks.vision.PoseLandmarker.create_from_options(options)

    def close(self) -> None:
        self._landmarker.close()

    def detect(self, rgb_frame: np.ndarray, timestamp_ms: int) -> dict[str, float | None]:
        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb_frame)
        result = self._landmarker.detect_for_video(image, timestamp_ms)
        empty = {"pose_lean": None, "shoulder_x": None, "shoulder_y": None}
        if not result.pose_landmarks:
            return empty
        landmarks = result.pose_landmarks[0]
        if len(landmarks) < 25:
            return empty
        left_shoulder = landmarks[11]
        right_shoulder = landmarks[12]
        left_hip = landmarks[23]
        right_hip = landmarks[24]
        shoulder_x = (float(left_shoulder.x) + float(right_shoulder.x)) / 2.0
        shoulder_y = (float(left_shoulder.y) + float(right_shoulder.y)) / 2.0
        hip_x = (float(left_hip.x) + float(right_hip.x)) / 2.0
        hip_y = (float(left_hip.y) + float(right_hip.y)) / 2.0
        dx = shoulder_x - hip_x
        dy = hip_y - shoulder_y
        lean = math.degrees(math.atan2(dx, dy if abs(dy) > 1e-6 else 1e-6))
        return {"pose_lean": lean, "shoulder_x": shoulder_x, "shoulder_y": shoulder_y}


class HandDetector:
    def __init__(self, model_path: str | Path):
        import mediapipe as mp

        self._mp = mp
        options = mp.tasks.vision.HandLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(
                model_asset_path=str(model_path),
                delegate=mp.tasks.BaseOptions.Delegate.CPU,
            ),
            running_mode=mp.tasks.vision.RunningMode.VIDEO,
            num_hands=2,
        )
        self._landmarker = mp.tasks.vision.HandLandmarker.create_from_options(options)
        self._prev_wrists: list[tuple[float, float]] = []

    def close(self) -> None:
        self._landmarker.close()

    def detect(
        self,
        rgb_frame: np.ndarray,
        timestamp_ms: int,
        face_x: float | None,
        face_y: float | None,
    ) -> dict[str, float | bool | None]:
        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb_frame)
        result = self._landmarker.detect_for_video(image, timestamp_ms)
        if not result.hand_landmarks:
            self._prev_wrists = []
            return {"hand_near_face": False, "hand_activity": None}
        wrists: list[tuple[float, float]] = []
        near_face = False
        for hand in result.hand_landmarks:
            wrist = hand[0]
            wrists.append((float(wrist.x), float(wrist.y)))
            if face_x is not None and face_y is not None:
                for point in hand:
                    dx = float(point.x) - face_x
                    dy = float(point.y) - face_y
                    if (dx * dx + dy * dy) ** 0.5 <= 0.18:
                        near_face = True
                        break
        activity = None
        if self._prev_wrists and wrists:
            distances = []
            for index, wrist in enumerate(wrists):
                if index < len(self._prev_wrists):
                    prev = self._prev_wrists[index]
                    distances.append(((wrist[0] - prev[0]) ** 2 + (wrist[1] - prev[1]) ** 2) ** 0.5)
            if distances:
                activity = sum(distances) / len(distances)
        self._prev_wrists = wrists
        return {"hand_near_face": near_face, "hand_activity": activity}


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
        self.pose = PoseDetector(models_dir / POSE_MODEL_NAME)
        self.hands = HandDetector(models_dir / HAND_MODEL_NAME)
        self._last_objects = {"person_present": None, "phone_visible": None}
        self._last_pose = {"pose_lean": None, "shoulder_x": None, "shoulder_y": None}
        self._last_hands = {"hand_near_face": None, "hand_activity": None}

    def close(self) -> None:
        self.face.close()
        self.objects.close()
        self.pose.close()
        self.hands.close()

    def observe(
        self,
        bgr_frame: np.ndarray,
        t: float,
        timestamp_ms: int,
        run_face: bool,
        run_objects: bool,
        motion_energy: float | None,
        previous: Observation | None,
        run_pose: bool = False,
        run_hands: bool = False,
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
            "mouth_open": previous.mouth_open if previous else None,
            "smile": previous.smile if previous else None,
            "brow_raise": previous.brow_raise if previous else None,
            "brow_furrow": previous.brow_furrow if previous else None,
            "face_x": previous.extras.get("face_x") if previous else None,
            "face_y": previous.extras.get("face_y") if previous else None,
        }
        if run_face:
            face = self.face.detect(rgb, timestamp_ms)
        if run_objects:
            self._last_objects = self.objects.detect(rgb, timestamp_ms)
        if run_pose:
            self._last_pose = self.pose.detect(rgb, timestamp_ms)
        if run_hands:
            self._last_hands = self.hands.detect(rgb, timestamp_ms, face.get("face_x"), face.get("face_y"))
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
            mouth_open=face["mouth_open"],
            smile=face["smile"],
            brow_raise=face["brow_raise"],
            brow_furrow=face["brow_furrow"],
            pose_lean=self._last_pose["pose_lean"],
            shoulder_x=self._last_pose["shoulder_x"],
            shoulder_y=self._last_pose["shoulder_y"],
            hand_near_face=self._last_hands["hand_near_face"],
            hand_activity=self._last_hands["hand_activity"],
            motion_energy=motion_energy,
            extras={"face_x": face.get("face_x"), "face_y": face.get("face_y")},
        )


def models_ready(cfg: dict[str, Any]) -> bool:
    models_dir = Path(cfg["models_dir"])
    needed = [FACE_MODEL_NAME, POSE_MODEL_NAME, HAND_MODEL_NAME]
    backend = str(cfg.get("detector_backend", "mediapipe")).lower()
    if backend == "yolo":
        needed.append("yolo11n.pt")
    else:
        needed.append(OBJECT_MODEL_NAME)
    return all((models_dir / name).exists() for name in needed)
