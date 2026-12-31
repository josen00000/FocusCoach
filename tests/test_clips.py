from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path

from focuscam.clips import ClipPlanner, enforce_retention


def _drive(planner: ClipPlanner, events: list[tuple[float, str]]):
    finished = []
    for t, state in events:
        finished.extend(planner.update(t, state))
    return finished


def test_short_looking_away_does_not_save_clip(cfg):
    planner = ClipPlanner(cfg)
    events = [(0.0, "focused_on_screen")]
    events += [(5.0, "looking_away")]
    events += [(5.0 + t, "looking_away") for t in range(1, 15)]
    events += [(20.0, "focused_on_screen")]
    events += [(40.0, "focused_on_screen")]
    finished = _drive(planner, events)
    leftover = planner.finish(40.0, "focused_on_screen")
    assert finished == []
    assert leftover == []


def test_long_looking_away_saves_clip(cfg):
    planner = ClipPlanner(cfg)
    events = [(0.0, "focused_on_screen"), (5.0, "looking_away")]
    events += [(5.0 + t, "looking_away") for t in range(1, 26)]
    finished = _drive(planner, events)
    assert finished
    job = finished[0]
    assert job.trigger_state == "looking_away"
    assert job.start_t == 0.0
    assert job.end_t == 25.0


def test_phone_visible_saves_clip_after_window(cfg):
    planner = ClipPlanner(cfg)
    events = [(0.0, "focused_on_screen"), (4.0, "phone_visible")]
    events += [(4.0 + t, "phone_visible") for t in range(1, 22)]
    finished = _drive(planner, events)
    assert finished
    assert finished[0].trigger_state == "phone_visible"


def test_away_clip_is_kept_when_another_clip_is_still_open(cfg):
    planner = ClipPlanner(cfg)
    events = [(0.0, "focused_on_screen"), (4.0, "phone_visible")]
    events += [(5.0 + t, "phone_visible") for t in range(0, 8)]
    events += [(13.0, "focused_on_screen"), (14.0, "away_from_desk")]
    events += [(14.0 + t, "away_from_desk") for t in range(1, 25)]
    finished = _drive(planner, events)
    leftover = planner.finish(40.0, "away_from_desk")
    triggers = [job.trigger_state for job in finished + leftover]
    assert "phone_visible" in triggers
    assert "away_from_desk" in triggers


def test_retention_deletes_old_clips(tmp_path: Path):
    old = tmp_path / "2026-12-01"
    old.mkdir()
    stale = old / "old.mp4"
    stale.write_bytes(b"old-clip")
    old_time = (datetime.now() - timedelta(days=20)).timestamp()
    os.utime(stale, (old_time, old_time))

    recent_dir = tmp_path / "2026-12-30"
    recent_dir.mkdir()
    recent = recent_dir / "new.mp4"
    recent.write_bytes(b"new-clip")

    deleted = enforce_retention(tmp_path, retention_days=14, disk_cap_gb=2)
    assert stale in deleted
    assert not stale.exists()
    assert recent.exists()


def test_disk_cap_deletes_oldest_first(tmp_path: Path):
    first = tmp_path / "a.mp4"
    second = tmp_path / "b.mp4"
    first.write_bytes(b"x" * 800)
    second.write_bytes(b"y" * 800)
    older = datetime.now().timestamp() - 100
    newer = datetime.now().timestamp()
    os.utime(first, (older, older))
    os.utime(second, (newer, newer))
    # Cap of about 1000 bytes.
    deleted = enforce_retention(tmp_path, retention_days=14, disk_cap_gb=1000 / (1024 ** 3))
    assert first in deleted
    assert not first.exists()
    assert second.exists()
