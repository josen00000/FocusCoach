"""Full-session video recording, retention, and free-disk checks."""

from __future__ import annotations

import logging
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

LOGGER = logging.getLogger("focuscam")

PREFERRED_CODECS = ("avc1", "mp4v")


def video_day_dir(videos_root: str | Path, when: datetime) -> Path:
    return Path(videos_root) / when.strftime("%Y-%m-%d")


def video_filename(session_id: str) -> str:
    safe = "".join(ch if ch.isalnum() or ch in {"-", "_"} else "-" for ch in session_id)
    return f"{safe or 'session'}.mp4"


def iter_video_files(videos_root: str | Path) -> list[Path]:
    root = Path(videos_root)
    if not root.exists():
        return []
    files = [path for path in root.rglob("*") if path.is_file() and path.suffix.lower() == ".mp4"]
    files.sort(key=lambda path: path.stat().st_mtime)
    return files


def enforce_video_retention(
    videos_root: str | Path,
    retention_days: float,
    now: datetime | None = None,
) -> list[Path]:
    """Delete session videos older than the retention window. Never delete by size."""
    deleted: list[Path] = []
    root = Path(videos_root)
    if not root.exists():
        return deleted
    now = now or datetime.now()
    cutoff = now - timedelta(days=float(retention_days))
    for path in iter_video_files(root):
        mtime = datetime.fromtimestamp(path.stat().st_mtime)
        if mtime < cutoff:
            path.unlink(missing_ok=True)
            deleted.append(path)

    if root.exists():
        for folder in sorted(root.glob("*"), reverse=True):
            if folder.is_dir() and not any(folder.iterdir()):
                folder.rmdir()
    return deleted


def free_disk_gb(path: str | Path) -> float:
    target = Path(path)
    probe = target if target.exists() else target.parent
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    usage = shutil.disk_usage(probe)
    return usage.free / (1024 ** 3)


def disk_space_warning(path: str | Path, warn_gb: float) -> str | None:
    free_gb = free_disk_gb(path)
    if free_gb < float(warn_gb):
        message = (
            f"Free disk space is {free_gb:.1f} GB, under the {float(warn_gb):.0f} GB warning line. "
            "FocusCam will keep recording."
        )
        LOGGER.warning(message)
        return message
    return None


class SessionVideoWriter:
    """Write one no-audio MP4 for a whole session."""

    def __init__(
        self,
        path: str | Path,
        fps: float,
        size: tuple[int, int],
        started_at: str,
    ):
        self.path = Path(path)
        self.fps = float(fps)
        self.size = (int(size[0]), int(size[1]))
        self.started_at = started_at
        self.codec: str | None = None
        self.frame_count = 0
        self._writer = None
        self._cv2 = None

    def open(self) -> str:
        import cv2

        self._cv2 = cv2
        self.path.parent.mkdir(parents=True, exist_ok=True)
        last_error = "no codec opened"
        for codec in PREFERRED_CODECS:
            writer = cv2.VideoWriter(
                str(self.path),
                cv2.VideoWriter_fourcc(*codec),
                self.fps,
                self.size,
            )
            if writer.isOpened():
                self._writer = writer
                self.codec = codec
                return codec
            writer.release()
            last_error = f"VideoWriter rejected codec {codec}"
        raise RuntimeError(f"Could not open session video {self.path}: {last_error}")

    def write(self, frame: Any) -> None:
        if self._writer is None or self._cv2 is None:
            raise RuntimeError("Session video writer is not open")
        height, width = frame.shape[:2]
        if (width, height) != self.size:
            frame = self._cv2.resize(frame, self.size)
        self._writer.write(frame)
        self.frame_count += 1

    def close(self) -> dict[str, Any] | None:
        if self._writer is not None:
            self._writer.release()
            self._writer = None
        if self.codec is None or self.frame_count <= 0 or not self.path.exists():
            return None
        return {
            "file": str(self.path),
            "width": self.size[0],
            "height": self.size[1],
            "fps": self.fps,
            "codec": self.codec,
            "started_at": self.started_at,
            "frame_count": self.frame_count,
        }


def rename_session_video(video: dict[str, Any] | None, new_session_id: str) -> dict[str, Any] | None:
    if not video or not video.get("file"):
        return video
    current = Path(video["file"])
    target = current.with_name(video_filename(new_session_id))
    if current == target or not current.exists():
        video = dict(video)
        video["file"] = str(target if current.exists() or target.exists() else current)
        return video
    target.parent.mkdir(parents=True, exist_ok=True)
    current.replace(target)
    updated = dict(video)
    updated["file"] = str(target)
    return updated
