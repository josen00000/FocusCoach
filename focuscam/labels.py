"""Optional in-session focus labels."""

from __future__ import annotations

import random
from typing import Any


class LabelScheduler:
    def __init__(self, cfg: dict[str, Any], planned_minutes: float, rng: random.Random | None = None):
        labels = cfg.get("labels") or {}
        self.mode = str(labels.get("mode", "off"))
        self.pending: list[float] = []
        if self.mode in {"off", "", "none"}:
            return
        rng = rng or random.Random()
        low = int(labels.get("min_prompts", 2))
        high = int(labels.get("max_prompts", 3))
        count = rng.randint(min(low, high), max(low, high))
        duration = max(60.0, float(planned_minutes) * 60.0)
        # Skip the first two minutes so calibration and settling are not interrupted.
        start = min(120.0, duration * 0.2)
        end = max(start + 30.0, duration - 30.0)
        picks = sorted(rng.uniform(start, end) for _ in range(count))
        self.pending = picks

    def due(self, elapsed_seconds: float) -> bool:
        if not self.pending:
            return False
        if elapsed_seconds >= self.pending[0]:
            self.pending.pop(0)
            return True
        return False
