"""Clip trigger planning, retention, and disk-cap cleanup."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from focuscam.constants import CLIP_TRIGGER_STATES


@dataclass
class ClipJob:
    trigger_t: float
    trigger_state: str
    start_t: float
    end_t: float
    ready_t: float


@dataclass
class _PendingClip:
    job: ClipJob
    looking_away_open: bool = False


class ClipPlanner:
    """Decide when a clip should be saved. Encoding is separate."""

    def __init__(self, cfg: dict[str, Any]):
        self.cfg = cfg
        self.prev_state = "unknown"
        self.pending: list[_PendingClip] = []

    def update(self, t: float, state: str) -> list[ClipJob]:
        finished: list[ClipJob] = []
        if self.prev_state == "focused_on_screen" and state in CLIP_TRIGGER_STATES:
            before = float(self.cfg["clip_before_seconds"])
            after = float(self.cfg["clip_after_seconds"])
            self.pending.append(
                _PendingClip(
                    job=ClipJob(
                        trigger_t=t,
                        trigger_state=state,
                        start_t=max(0.0, t - before),
                        end_t=t + after,
                        ready_t=t + after,
                    ),
                    looking_away_open=(state == "looking_away"),
                )
            )

        still_pending: list[_PendingClip] = []
        min_away = float(self.cfg["looking_away_clip_min_seconds"])
        for item in self.pending:
            job = item.job
            if job.trigger_state == "looking_away":
                if state == "looking_away":
                    item.looking_away_open = True
                elif item.looking_away_open:
                    lasted = t - job.trigger_t
                    item.looking_away_open = False
                    if lasted < min_away:
                        continue
                lasted = t - job.trigger_t
                if lasted >= min_away and t >= job.ready_t:
                    finished.append(job)
                    continue
                if not item.looking_away_open and lasted < min_away:
                    continue
                still_pending.append(item)
            else:
                if t >= job.ready_t:
                    finished.append(job)
                else:
                    still_pending.append(item)
        self.pending = still_pending
        self.prev_state = state
        return finished

    def finish(self, t: float, state: str) -> list[ClipJob]:
        finished: list[ClipJob] = []
        min_away = float(self.cfg["looking_away_clip_min_seconds"])
        for item in self.pending:
            job = item.job
            if job.trigger_state == "looking_away" and (t - job.trigger_t) < min_away:
                continue
            job.end_t = min(job.end_t, t)
            finished.append(job)
        self.pending = []
        self.prev_state = state
        return finished


def clip_day_dir(clips_root: str | Path, when: datetime) -> Path:
    return Path(clips_root) / when.strftime("%Y-%m-%d")


def clip_filename(when: datetime, trigger_state: str) -> str:
    stamp = when.strftime("%H%M%S")
    return f"{stamp}_{trigger_state}.mp4"


def iter_clip_files(clips_root: str | Path) -> list[Path]:
    root = Path(clips_root)
    if not root.exists():
        return []
    files = [path for path in root.rglob("*") if path.is_file() and path.suffix.lower() == ".mp4"]
    files.sort(key=lambda path: path.stat().st_mtime)
    return files


def enforce_retention(
    clips_root: str | Path,
    retention_days: float,
    disk_cap_gb: float,
    now: datetime | None = None,
) -> list[Path]:
    """Delete clips older than the retention window, then oldest files over the cap."""
    deleted: list[Path] = []
    root = Path(clips_root)
    if not root.exists():
        return deleted
    now = now or datetime.now()
    cutoff = now - timedelta(days=float(retention_days))
    for path in iter_clip_files(root):
        mtime = datetime.fromtimestamp(path.stat().st_mtime)
        if mtime < cutoff:
            path.unlink(missing_ok=True)
            deleted.append(path)

    cap_bytes = float(disk_cap_gb) * 1024 * 1024 * 1024
    remaining = iter_clip_files(root)
    total = sum(path.stat().st_size for path in remaining)
    for path in remaining:
        if total <= cap_bytes:
            break
        size = path.stat().st_size
        path.unlink(missing_ok=True)
        deleted.append(path)
        total -= size

    # Remove empty date folders.
    if root.exists():
        for folder in sorted(root.glob("*"), reverse=True):
            if folder.is_dir() and not any(folder.iterdir()):
                folder.rmdir()
    return deleted


def write_mp4(path: str | Path, frames: list[Any], fps: float, size: tuple[int, int]) -> None:
    """Write BGR frames to an MP4 with no audio track."""
    import cv2

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    width, height = size
    writer = cv2.VideoWriter(
        str(target),
        cv2.VideoWriter_fourcc(*"mp4v"),
        float(fps),
        (width, height),
    )
    if not writer.isOpened():
        raise RuntimeError(f"Could not open VideoWriter for {target}")
    try:
        for frame in frames:
            resized = cv2.resize(frame, (width, height))
            writer.write(resized)
    finally:
        writer.release()
