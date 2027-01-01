"""Load FocusCam configuration."""

from __future__ import annotations

import json
import os
from copy import deepcopy
from pathlib import Path
from typing import Any


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def default_config_path() -> Path:
    return repo_root() / "config.default.json"


def user_config_path() -> Path:
    return repo_root() / "config.json"


def _read_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"Config file {path} must contain a JSON object")
    return data


def _deep_merge(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    merged = deepcopy(base)
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _looks_like_windows_path(value: str) -> bool:
    return len(value) >= 3 and value[1] == ":" and value[0].isalpha()


def apply_dev_paths(cfg: dict[str, Any]) -> dict[str, Any]:
    """On non-Windows machines, keep the same filenames under ./data."""
    if os.name == "nt":
        return cfg
    if os.environ.get("FOCUSCAM_USE_WINDOWS_PATHS") == "1":
        return cfg
    data = Path(os.environ.get("FOCUSCAM_DATA_DIR", repo_root() / "data"))
    remapped = dict(cfg)
    mapping = {
        "output_path": data / "Jarvis" / "focus-vision.json",
        "signal_path": data / "Jarvis" / "focus-active.json",
        "sessions_path": data / "Jarvis" / "focus-sessions.json",
        "marks_path": data / "Jarvis" / "focus-marks.jsonl",
        "status_path": data / "Jarvis" / "focuscam-status.json",
        "clips_dir": data / "FocusCam" / "clips",
        "videos_dir": data / "FocusCam" / "videos",
        "data_dir": data / "FocusCam" / "data",
    }
    for key, fallback in mapping.items():
        current = str(cfg.get(key, ""))
        if not current or _looks_like_windows_path(current):
            remapped[key] = str(fallback)
    return remapped


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    cfg = _read_json(default_config_path())
    chosen = Path(path) if path else user_config_path()
    if chosen.exists():
        cfg = _deep_merge(cfg, _read_json(chosen))
    models_dir = Path(cfg.get("models_dir", "models"))
    if not models_dir.is_absolute():
        cfg["models_dir"] = str(repo_root() / models_dir)
    return apply_dev_paths(cfg)


def save_user_config(cfg: dict[str, Any], path: str | Path | None = None) -> Path:
    target = Path(path) if path else user_config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(cfg, handle, indent=2)
        handle.write("\n")
    return target
