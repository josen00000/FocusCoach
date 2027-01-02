"""Read-only ActivityWatch fetch and distracting-app classification."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

from focuscam.timeutil import parse_iso, to_iso


def _get_json(url: str, timeout: float) -> Any:
    request = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def classify_event(
    app: str,
    title: str,
    patterns: list[str],
    game_exes: list[str],
) -> str | None:
    haystack = f"{app} {title}".lower()
    for pattern in patterns:
        token = str(pattern).strip().lower()
        if token and token in haystack:
            return token
    app_name = Path(str(app)).name.lower()
    for exe in game_exes:
        name = str(exe).strip().lower()
        if name and (app_name == name or app_name == f"{name}.exe" or name in app_name):
            return "game"
    return None


def distracting_spans(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    spans = []
    for event in events:
        if not event.get("distracting"):
            continue
        spans.append(
            {
                "start": event["start"],
                "end": event["end"],
                "category": event.get("category") or "distracting",
            }
        )
    return spans


def _event_bounds(event: dict[str, Any], tz_name: str) -> tuple[str, str] | None:
    stamp = event.get("timestamp")
    if not stamp:
        return None
    start = parse_iso(str(stamp))
    duration = float(event.get("duration") or 0.0)
    end = start.timestamp() + duration
    end_dt = datetime.fromtimestamp(end, tz=start.tzinfo)
    return to_iso(start, tz_name), to_iso(end_dt, tz_name)


def fetch_session_activity(
    cfg: dict[str, Any],
    started_at: str,
    ended_at: str,
) -> dict[str, Any]:
    base = str(cfg.get("activitywatch_url", "http://localhost:5600")).rstrip("/")
    timeout = float(cfg.get("activitywatch_timeout_seconds", 2))
    tz_name = cfg.get("timezone", "America/Chicago")
    patterns = list(cfg.get("distracting_patterns") or [])
    game_exes = list(cfg.get("game_exes") or [])
    try:
        buckets = _get_json(f"{base}/api/0/buckets/", timeout)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        return {
            "aw_status": "unreachable",
            "error": str(exc),
            "window_events": [],
            "afk_events": [],
            "distracting_app_spans": [],
        }

    window_events: list[dict[str, Any]] = []
    afk_events: list[dict[str, Any]] = []
    query = urllib.parse.urlencode({"start": started_at, "end": ended_at})
    for bucket_id, meta in (buckets or {}).items():
        bucket_type = str((meta or {}).get("type") or bucket_id)
        if not (
            str(bucket_id).startswith("aw-watcher-window")
            or str(bucket_id).startswith("aw-watcher-afk")
            or bucket_type in {"currentwindow", "afkstatus"}
        ):
            continue
        try:
            events = _get_json(f"{base}/api/0/buckets/{urllib.parse.quote(str(bucket_id))}/events?{query}", timeout)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
            continue
        for raw in events or []:
            bounds = _event_bounds(raw, tz_name)
            if bounds is None:
                continue
            start, end = bounds
            data = raw.get("data") or {}
            if str(bucket_id).startswith("aw-watcher-afk") or bucket_type == "afkstatus":
                afk_events.append(
                    {
                        "start": start,
                        "end": end,
                        "status": data.get("status"),
                    }
                )
                continue
            app = str(data.get("app") or "")
            title = str(data.get("title") or "")
            category = classify_event(app, title, patterns, game_exes)
            window_events.append(
                {
                    "start": start,
                    "end": end,
                    "app": app,
                    "title": title,
                    "distracting": category is not None,
                    "category": category,
                }
            )

    return {
        "aw_status": "ok",
        "error": None,
        "window_events": window_events,
        "afk_events": afk_events,
        "distracting_app_spans": distracting_spans(window_events),
    }


def write_aw_json(path: str | Path, payload: dict[str, Any]) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    return target
