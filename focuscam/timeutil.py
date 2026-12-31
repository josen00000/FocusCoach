"""America/Chicago timestamps with an explicit offset."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

DEFAULT_TZ_NAME = "America/Chicago"


def zone(name: str = DEFAULT_TZ_NAME) -> ZoneInfo:
    return ZoneInfo(name)


def now(tz_name: str = DEFAULT_TZ_NAME) -> datetime:
    return datetime.now(zone(tz_name))


def to_iso(dt: datetime, tz_name: str = DEFAULT_TZ_NAME) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=zone(tz_name))
    else:
        dt = dt.astimezone(zone(tz_name))
    return dt.isoformat(timespec="milliseconds")


def parse_iso(value: str) -> datetime:
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=zone())
    return dt


def add_seconds(dt: datetime, seconds: float) -> datetime:
    return dt + timedelta(seconds=seconds)


def overlap_seconds(
    a_start: datetime,
    a_end: datetime,
    b_start: datetime,
    b_end: datetime,
) -> float:
    start = max(a_start, b_start)
    end = min(a_end, b_end)
    return max(0.0, (end - start).total_seconds())


def ensure_aware(dt: datetime, tz_name: str = DEFAULT_TZ_NAME) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=zone(tz_name))
    return dt.astimezone(zone(tz_name))


def utc_now() -> datetime:
    return datetime.now(timezone.utc)
