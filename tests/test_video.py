from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from focuscam.output import validate_session
from focuscam.recorder import replay_observations
from focuscam.selftest import build_synthetic_session
from focuscam.timeutil import zone
from focuscam.video import SessionVideoWriter, enforce_video_retention, video_filename


def test_video_retention_deletes_files_older_than_30_days(tmp_path: Path):
    old_dir = tmp_path / "2026-11-01"
    old_dir.mkdir()
    stale = old_dir / "old-session.mp4"
    stale.write_bytes(b"old-video")
    old_time = (datetime.now() - timedelta(days=31)).timestamp()
    os.utime(stale, (old_time, old_time))

    recent_dir = tmp_path / "2026-12-30"
    recent_dir.mkdir()
    recent = recent_dir / "new-session.mp4"
    recent.write_bytes(b"new-video")

    deleted = enforce_video_retention(tmp_path, retention_days=30)
    assert stale in deleted
    assert not stale.exists()
    assert recent.exists()


def test_video_retention_never_deletes_by_size(tmp_path: Path):
    first = tmp_path / "a.mp4"
    second = tmp_path / "b.mp4"
    first.write_bytes(b"x" * 800)
    second.write_bytes(b"y" * 800)
    older = datetime.now().timestamp() - 100
    newer = datetime.now().timestamp()
    os.utime(first, (older, older))
    os.utime(second, (newer, newer))

    deleted = enforce_video_retention(tmp_path, retention_days=30)
    assert deleted == []
    assert first.exists()
    assert second.exists()


def test_session_record_includes_video_field(cfg, calibration, tmp_path: Path):
    started = datetime(2026, 12, 31, 9, 0, tzinfo=zone())
    session = replay_observations(cfg, build_synthetic_session(cfg), "video-1", started, calibration)
    assert "video" in session
    session["video"] = {
        "file": str(tmp_path / "videos" / "2026-12-31" / f"{video_filename('video-1')}"),
        "width": 1280,
        "height": 720,
        "fps": 10,
        "codec": "avc1",
        "started_at": "2026-12-31T09:00:00.120-06:00",
        "frame_count": 120,
    }
    validate_session(session)
    assert session["video"]["codec"] == "avc1"
    assert session["video"]["started_at"].endswith("-06:00")


def test_failed_recording_writes_null_video(cfg, calibration):
    started = datetime(2026, 12, 31, 9, 0, tzinfo=zone())
    session = replay_observations(cfg, build_synthetic_session(cfg), "video-null", started, calibration)
    session["video"] = None
    session["camera_errors"].append(
        {"at": session["started_at"], "message": "session video recording failed: camera busy"}
    )
    validate_session(session)
    assert session["video"] is None


def test_session_video_writer_records_frames(tmp_path: Path):
    cv2 = pytest.importorskip("cv2")
    np = pytest.importorskip("numpy")
    path = tmp_path / "session.mp4"
    writer = SessionVideoWriter(path, fps=10, size=(64, 48), started_at="2026-12-31T09:00:00.000-06:00")
    codec = writer.open()
    assert codec in {"avc1", "mp4v"}
    frame = np.zeros((48, 64, 3), dtype=np.uint8)
    writer.write(frame)
    writer.write(frame)
    meta = writer.close()
    assert meta is not None
    assert meta["frame_count"] == 2
    assert meta["codec"] == codec
    assert path.exists()
    cap = cv2.VideoCapture(str(path))
    assert cap.isOpened()
    cap.release()
