"""Time-window features used later by the personal model."""

from __future__ import annotations

from typing import Any

from focuscam.output import missing_feature_window
from focuscam.states import TimelineSegment, seconds_in_states
from focuscam.types import Observation


def _mean(values: list[float]) -> float | None:
    if not values:
        return None
    return sum(values) / len(values)


class WindowTracker:
    def __init__(self, window_sizes: list[int], gaze_jump_threshold: float):
        self.window_sizes = list(window_sizes)
        self.gaze_jump_threshold = gaze_jump_threshold
        self.samples: list[Observation] = []
        self.states: list[tuple[float, str]] = []
        self.next_close = {size: float(size) for size in self.window_sizes}
        self.origin_t: float | None = None

    def add(self, obs: Observation, state: str) -> None:
        if self.origin_t is None:
            self.origin_t = obs.t
        self.samples.append(obs)
        self.states.append((obs.t, state))

    def _relative(self, t: float) -> float:
        assert self.origin_t is not None
        return t - self.origin_t

    def collect_ready(
        self,
        now_t: float,
        segments: list[TimelineSegment],
        iso_for,
        force: bool = False,
    ) -> list[dict[str, Any]]:
        if self.origin_t is None:
            return []
        elapsed = self._relative(now_t)
        windows: list[dict[str, Any]] = []
        for size in self.window_sizes:
            while self.next_close[size] <= elapsed or (
                force and self.next_close[size] - size < elapsed
            ):
                end_rel = self.next_close[size] if not force else min(self.next_close[size], elapsed)
                start_rel = end_rel - size
                if force and end_rel - start_rel < size and self.next_close[size] > elapsed:
                    # Emit a partial trailing window only when forced at session end
                    # and at least one sample landed in it.
                    start_rel = max(0.0, self.next_close[size] - size)
                    end_rel = elapsed
                    if end_rel <= start_rel:
                        break
                start_t = self.origin_t + start_rel
                end_t = self.origin_t + end_rel
                windows.append(self._features_for(start_t, end_t, size, segments, iso_for))
                if force and self.next_close[size] > elapsed:
                    self.next_close[size] = elapsed + size
                    break
                self.next_close[size] += size
        return windows

    def _samples_in(self, start_t: float, end_t: float) -> list[Observation]:
        return [sample for sample in self.samples if start_t <= sample.t < end_t or (sample.t == end_t and end_t == sample.t)]

    def _features_for(
        self,
        start_t: float,
        end_t: float,
        size: int,
        segments: list[TimelineSegment],
        iso_for,
    ) -> dict[str, Any]:
        start_iso = iso_for(start_t)
        end_iso = iso_for(end_t)
        samples = [sample for sample in self.samples if start_t <= sample.t <= end_t]
        if not samples:
            return missing_feature_window(start_iso, end_iso, size)

        head_rates: list[float] = []
        blink_onsets = 0
        prev_blink = False
        gaze_jumps = 0
        prev_gaze: tuple[float, float] | None = None
        motion_values: list[float] = []
        face_samples = 0

        prev_face: Observation | None = None
        for sample in samples:
            if sample.motion_energy is not None:
                motion_values.append(sample.motion_energy)
            if sample.face_present:
                face_samples += 1
            blinking = sample.blink_score is not None and sample.blink_score >= 0.5
            if blinking and not prev_blink:
                blink_onsets += 1
            prev_blink = blinking
            if sample.gaze_x is not None and sample.gaze_y is not None:
                if prev_gaze is not None:
                    dx = sample.gaze_x - prev_gaze[0]
                    dy = sample.gaze_y - prev_gaze[1]
                    if (dx * dx + dy * dy) ** 0.5 >= self.gaze_jump_threshold:
                        gaze_jumps += 1
                prev_gaze = (sample.gaze_x, sample.gaze_y)
            if (
                prev_face is not None
                and sample.yaw is not None
                and sample.pitch is not None
                and prev_face.yaw is not None
                and prev_face.pitch is not None
            ):
                dt = sample.t - prev_face.t
                if dt > 0:
                    dyaw = sample.yaw - prev_face.yaw
                    dpitch = sample.pitch - prev_face.pitch
                    head_rates.append(((dyaw * dyaw + dpitch * dpitch) ** 0.5) / dt)
            if sample.face_present:
                prev_face = sample

        duration = max(end_t - start_t, 1e-6)
        seconds = seconds_in_states(segments, start_t, end_t)
        return {
            "start": start_iso,
            "end": end_iso,
            "window_seconds": size,
            "head_movement_rate": _mean(head_rates),
            "blink_rate": (blink_onsets / duration) if face_samples else None,
            "gaze_jump_count": gaze_jumps if face_samples else None,
            "fidget_motion_energy": _mean(motion_values),
            "seconds_per_state": seconds,
        }
