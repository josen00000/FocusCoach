"""Session matching and the optional Jarvis focus-active.json signal."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from focuscam.timeutil import overlap_seconds, parse_iso


def load_jarvis_sessions(path: str | Path) -> list[dict[str, Any]]:
    target = Path(path)
    if not target.exists():
        return []
    with target.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    sessions = data.get("sessions", data if isinstance(data, list) else [])
    if not isinstance(sessions, list):
        return []
    return [item for item in sessions if isinstance(item, dict)]


def match_jarvis_session(
    started_at: str,
    ended_at: str,
    jarvis_sessions: list[dict[str, Any]],
) -> str | None:
    """Pick the Jarvis session whose time range overlaps this FocusCam session most."""
    start = parse_iso(started_at)
    end = parse_iso(ended_at)
    best_id = None
    best_overlap = 0.0
    for item in jarvis_sessions:
        session_id = item.get("id")
        raw_start = item.get("started_at")
        raw_end = item.get("ended_at") or item.get("saved_at")
        if not session_id or not raw_start or not raw_end:
            continue
        try:
            other_start = parse_iso(str(raw_start))
            other_end = parse_iso(str(raw_end))
        except ValueError:
            continue
        overlap = overlap_seconds(start, end, other_start, other_end)
        if overlap > best_overlap:
            best_overlap = overlap
            best_id = str(session_id)
    return best_id


def read_signal(path: str | Path) -> dict[str, Any] | None:
    """Return the active signal, or None when no session is running.

    Contract:
    - While a session runs: {"session_id","started_at","planned_minutes"}
    - When it ends: the file is deleted, or it contains {"active": false}
    """
    target = Path(path)
    if not target.exists():
        return None
    try:
        with target.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    if data.get("active") is False:
        return None
    if data.get("session_id") or data.get("started_at"):
        return data
    return None


class SignalWatcher:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._was_active = False
        self._last_id: str | None = None

    def poll(self) -> tuple[str | None, dict[str, Any] | None]:
        signal = read_signal(self.path)
        active = signal is not None
        event = None
        if active and not self._was_active:
            event = "start"
        elif not active and self._was_active:
            event = "stop"
        elif active and self._was_active:
            session_id = str(signal.get("session_id") or "")
            if session_id and self._last_id and session_id != self._last_id:
                event = "restart"
        self._was_active = active
        self._last_id = str(signal.get("session_id")) if signal and signal.get("session_id") else None
        return event, signal
