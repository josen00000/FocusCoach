"""Hotkey labels for focus_start and slipped."""

from __future__ import annotations


class DebouncedPress:
    """Accept a press unless it lands inside the debounce window."""

    def __init__(self, debounce_seconds: float = 3.0):
        self.debounce_seconds = float(debounce_seconds)
        self.last_t: float | None = None

    def accept(self, t: float) -> bool:
        if self.last_t is not None and (t - self.last_t) < self.debounce_seconds:
            return False
        self.last_t = t
        return True


# Compatibility alias for older tests.
LostFocusMarker = DebouncedPress
