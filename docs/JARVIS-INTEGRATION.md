# Jarvis integration

FocusCam never writes `focus-active.json` or `focus-marks.jsonl`. Those files belong to Jarvis.

Jarvis home page files live in:

`C:\Users\josen\Josenfile\Jarvis\`

FocusCam polls them while it is running as a minimized background watcher.

## `focus-active.json`

Path:

`C:\Users\josen\Josenfile\Jarvis\focus-active.json`

FocusCam polls this file about every 2 seconds.

### Start a session

Write the file atomically (temp file, then rename):

```json
{
  "session_id": "the-same-id-later-stored-in-focus-sessions.json",
  "started_at": "2026-12-31T09:00:00.000-06:00",
  "planned_minutes": 45
}
```

`{"active": true, ...}` with the same fields is also accepted.

FocusCam then:

- starts a session with that `session_id`
- turns the camera on and shows the red indicator
- writes an implicit label `{type: "focus_start", t: session start, source: "session_start"}`

Sessions are 45 minutes. If the file never goes away, FocusCam safety-stops at `planned_minutes + 15`.

### End a session

Either delete `focus-active.json`, or write:

```json
{
  "active": false
}
```

FocusCam stops the camera and saves the session.

Manual `Ctrl+Shift+F` still starts or stops a session if the signal file is absent.

## `focus-marks.jsonl`

Path:

`C:\Users\josen\Josenfile\Jarvis\focus-marks.jsonl`

Jarvis appends one JSON object per line. FocusCam tails this file only while a session is running. A missing file means no marks.

### Slipped button

```json
{"session_id": "the-same-id-later-stored-in-focus-sessions.json", "type": "slipped", "t": "2026-12-31T09:20:00.000-06:00"}
```

### Back to focus button

```json
{"session_id": "the-same-id-later-stored-in-focus-sessions.json", "type": "back_to_focus", "t": "2026-12-31T09:24:00.000-06:00"}
```

FocusCam records a mark only when `session_id` matches the running session. Marks for other sessions are ignored. The same mark type is debounced for 3 seconds.

Hotkeys still work:

- `Ctrl+Shift+L` records `slipped` with `source: "hotkey"`
- `Ctrl+Shift+B` records `back_to_focus` with `source: "hotkey"`

Jarvis marks use `source: "jarvis"`.

## What Jarvis must do

1. **Start session:** write `focus-active.json` with `session_id`, `started_at`, and `planned_minutes` (45).
2. **Slipped:** append a `slipped` line to `focus-marks.jsonl`.
3. **Back to focus:** append a `back_to_focus` line to `focus-marks.jsonl`.
4. **Session end:** delete `focus-active.json` or write `{"active": false}`.

Leave FocusCam running. Setup puts a minimized shortcut on the desktop and in the Windows Startup folder.

## What FocusCam writes

FocusCam writes only its own outputs:

- `C:\Users\josen\Josenfile\Jarvis\focus-vision.json`
- `C:\Users\josen\Josenfile\FocusCam\data\<YYYY-MM-DD>\<session_id>.features.jsonl`
- `C:\Users\josen\Josenfile\FocusCam\data\<YYYY-MM-DD>\<session_id>.aw.json`
- `C:\Users\josen\Josenfile\FocusCam\videos\<YYYY-MM-DD>\<session_id>.mp4`
