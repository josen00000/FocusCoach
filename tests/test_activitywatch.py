from __future__ import annotations

from focuscam.activitywatch import classify_event, distracting_spans, fetch_session_activity


def test_classify_distracting_titles_and_games():
    patterns = ["youtube", "reddit", "dota2"]
    assert classify_event("chrome.exe", "YouTube - funny", patterns, []) == "youtube"
    assert classify_event("chrome.exe", "Inbox", patterns, []) is None
    assert classify_event("dota2.exe", "Dota 2", patterns, ["dota2.exe"]) == "dota2"
    assert classify_event("game.exe", "My Game", [], ["game.exe"]) == "game"


def test_distracting_spans_drop_titles():
    spans = distracting_spans(
        [
            {
                "start": "2026-12-31T09:00:00.000-06:00",
                "end": "2026-12-31T09:05:00.000-06:00",
                "app": "chrome.exe",
                "title": "YouTube",
                "distracting": True,
                "category": "youtube",
            }
        ]
    )
    assert spans == [
        {
            "start": "2026-12-31T09:00:00.000-06:00",
            "end": "2026-12-31T09:05:00.000-06:00",
            "category": "youtube",
        }
    ]


def test_unreachable_activitywatch_is_recorded(cfg):
    cfg = dict(cfg)
    cfg["activitywatch_url"] = "http://127.0.0.1:1"
    cfg["activitywatch_timeout_seconds"] = 0.2
    payload = fetch_session_activity(
        cfg,
        "2026-12-31T09:00:00.000-06:00",
        "2026-12-31T09:45:00.000-06:00",
    )
    assert payload["aw_status"] == "unreachable"
    assert payload["distracting_app_spans"] == []
