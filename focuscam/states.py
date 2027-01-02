"""Presence-only live state: present vs away_from_desk."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from focuscam.constants import PRESENCE_STATES
from focuscam.types import Observation


def person_or_face_present(obs: Observation) -> bool:
    if obs.face_present:
        return True
    return obs.person_present is True


def classify_presence(obs: Observation) -> str:
    if not obs.camera_ok:
        return "away_from_desk"
    if person_or_face_present(obs):
        return "present"
    return "away_from_desk"


@dataclass
class TimelineSegment:
    start_t: float
    end_t: float
    state: str


class PresenceSmoother:
    """Hold away_from_desk for about 7 seconds before switching."""

    def __init__(self, cfg: dict[str, Any]):
        self.cfg = cfg
        self.current = "present"
        self.candidate: str | None = None
        self.candidate_since: float | None = None
        self.segment_start: float | None = None
        self.segments: list[TimelineSegment] = []
        self.last_t: float | None = None

    def _hold_for(self, state: str) -> float:
        if state == "away_from_desk":
            return float(self.cfg.get("away_hold_seconds", 7.0))
        return float(self.cfg.get("present_hold_seconds", 2.5))

    def _close_segment(self, end_t: float) -> None:
        if self.segment_start is None:
            self.segment_start = end_t
            return
        if end_t > self.segment_start:
            self.segments.append(TimelineSegment(self.segment_start, end_t, self.current))
        self.segment_start = end_t

    def update(self, obs: Observation) -> str:
        t = obs.t
        if self.segment_start is None:
            self.segment_start = t
        raw = classify_presence(obs)
        if raw not in PRESENCE_STATES:
            raw = "away_from_desk"

        if raw == self.current:
            self.candidate = None
            self.candidate_since = None
            self.last_t = t
            return self.current

        if self.candidate != raw:
            self.candidate = raw
            self.candidate_since = t
            self.last_t = t
            return self.current

        assert self.candidate_since is not None
        if t - self.candidate_since >= self._hold_for(raw):
            self._close_segment(t)
            self.current = raw
            self.candidate = None
            self.candidate_since = None
        self.last_t = t
        return self.current

    def finish(self, end_t: float | None = None) -> list[TimelineSegment]:
        t = end_t if end_t is not None else self.last_t
        if t is None:
            return list(self.segments)
        self._close_segment(t)
        return list(self.segments)


# Compatibility aliases for leftover imports.
StateSmoother = PresenceSmoother
