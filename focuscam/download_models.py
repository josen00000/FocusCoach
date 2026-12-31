"""Download local model files once at setup."""

from __future__ import annotations

import argparse
import sys
import urllib.request
from pathlib import Path

from focuscam.config import load_config, repo_root
from focuscam.constants import (
    FACE_MODEL_NAME,
    FACE_MODEL_URL,
    HAND_MODEL_NAME,
    HAND_MODEL_URL,
    OBJECT_MODEL_NAME,
    OBJECT_MODEL_URL,
    POSE_MODEL_NAME,
    POSE_MODEL_URL,
    YOLO_MODEL_NAME,
    YOLO_MODEL_URL,
)


def download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        print(f"Already present: {dest}")
        return
    print(f"Downloading {url}")
    tmp = dest.with_suffix(dest.suffix + ".part")
    urllib.request.urlretrieve(url, tmp)
    tmp.replace(dest)
    print(f"Saved {dest} ({dest.stat().st_size} bytes)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Download FocusCam models")
    parser.add_argument("--yolo", action="store_true", help="Also download YOLO11n weights")
    parser.add_argument("--config", default=None)
    args = parser.parse_args(argv)
    cfg = load_config(args.config)
    models_dir = Path(cfg["models_dir"])
    download(FACE_MODEL_URL, models_dir / FACE_MODEL_NAME)
    download(OBJECT_MODEL_URL, models_dir / OBJECT_MODEL_NAME)
    download(POSE_MODEL_URL, models_dir / POSE_MODEL_NAME)
    download(HAND_MODEL_URL, models_dir / HAND_MODEL_NAME)
    if args.yolo:
        download(YOLO_MODEL_URL, models_dir / YOLO_MODEL_NAME)
    print(f"Models are in {models_dir}")
    print(f"Repo root: {repo_root()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
