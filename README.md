# FocusCam

FocusCam is a local Windows data-collection tool for Josen's focus sessions. It records webcam features, presence, self-labels, ActivityWatch activity, and a full-session video so a personal model can be trained later. It does **not** judge looking away, gaze, or closed eyes.

The camera is on only during a session. A small always-on-top window shows a red dot while the camera is open.

This repository is the FocusCoach home for that collector. Short Windows steps are also in `START-HERE.txt`.

## Hardware status

Unit tests and the synthetic self-test can run on a machine with no webcam. The code is **untested on real Windows hardware**. Webcam capture, Pose/Hands models, 1280x720 video, global hotkeys, ActivityWatch on `localhost:5600`, MP4 writing, and `setup.bat` still need a first run on the PC.

## Setup

1. Clone this repository onto the Windows PC:

```bat
git clone https://github.com/josen00000/FocusCoach.git
cd FocusCoach
```

2. Double-click `setup.bat`.
3. If Windows asks, allow the script to run. Setup looks for Python 3.11 or 3.12, creates `.venv`, installs the pinned packages, downloads the face, object, pose, and hand models into `models\`, writes `config.json`, and puts a minimized **FocusCam** shortcut on the desktop and in Startup.
4. Run a first check:

```bat
run.bat --self-test
```

That check uses synthetic detector output and does not need the webcam. It should end with `Self-test passed`.

## First test session

1. Leave FocusCam running. Setup starts it minimized.
2. Start the 45-minute session from the Jarvis home page. Jarvis writes `focus-active.json`. FocusCam turns the camera on and shows the red indicator. Session start is the focus start.
3. Use the Jarvis **Slipped** and **Back to focus** buttons, or the hotkeys below.
4. For a camera check, run:

```bat
run.bat --demo
```

The demo sits, leaves the chair, comes back, marks slipped, then marks back to focus.

5. End the session from Jarvis, or press `Ctrl+Shift+F`.

Hotkeys:

- `Ctrl+Shift+F` start or stop the session
- `Ctrl+Shift+L` mark `slipped`
- `Ctrl+Shift+B` mark `back_to_focus`

`Ctrl+Shift+N` is an alias for slipped. There is no `Ctrl+Shift+S` key. FocusCam never asks a question. Presses of the same label within 3 seconds are ignored.

The Jarvis file contracts are in `docs/JARVIS-INTEGRATION.md`. FocusCam never writes `focus-active.json` or `focus-marks.jsonl`. If the active file never goes away, FocusCam safety-stops at `planned_minutes + 15`.

## Live presence

The only live state is:

| State | Meaning |
| --- | --- |
| `present` | A face or a person is in frame. |
| `away_from_desk` | Neither a face nor a person was seen for about 7 seconds. |

Phone detection is stored as a raw event in the local features file. It is not a live judgment.

## Files written

Live status for the Jarvis home page:

`C:\Users\josen\Josenfile\Jarvis\focuscam-status.json`

FocusCam writes this file about every 2 seconds, including idle watcher mode. Jarvis treats the camera as offline if `updated_at` is older than 10 seconds. After a session finishes saving, `camera` stays `saved` until the next session starts. On clean exit FocusCam writes `camera: "ready"`. The contract is in `docs/JARVIS-INTEGRATION.md`.

Jarvis summary, non-sensitive only:

`C:\Users\josen\Josenfile\Jarvis\focus-vision.json`

Each session in that file contains only:

- `session_id`, `started_at`, `ended_at`
- `video` `{file, width, height, fps, codec, started_at, frame_count}` or `null`
- `presence` timeline (`present` / `away_from_desk`)
- `labels` (`focus_start` / `slipped` / `back_to_focus` with `t`, `video_offset_seconds`, and `source`)
- `distracting_app_spans` (`start`, `end`, `category` only)
- `aw_status`
- `camera_errors`

Window titles, app names, and raw features stay out of that file.

Local training data:

`C:\Users\josen\Josenfile\FocusCam\data\<YYYY-MM-DD>\<session_id>.features.jsonl`

Each line is one 10-second window with raw values: face present fraction, head yaw/pitch/roll, gaze offsets, blink count, mouth/brow blendshapes, pose lean and shoulder movement, hand-near-face and hand activity, motion energy, phone detection count, and person-present fraction.

`C:\Users\josen\Josenfile\FocusCam\data\<YYYY-MM-DD>\<session_id>.aw.json`

ActivityWatch window and AFK events for the session span, including titles, stay in this local file only.

Session video, no audio:

`C:\Users\josen\Josenfile\FocusCam\videos\<YYYY-MM-DD>\<session_id>.mp4`

## ActivityWatch

At session end FocusCam reads `http://localhost:5600` (read-only): `aw-watcher-window` and AFK events. Each window event is marked distracting when the app or title matches `distracting_patterns` in `config.json` (youtube, bilibili, tiktok, twitch, reddit, netflix, steam, dota2) or `game_exes`. If ActivityWatch is unreachable, `aw_status` is `unreachable` and the session still saves.

## Session video

FocusCam asks the camera for 1280x720 at 10 fps and records the whole session. Live analysis still uses the full camera frames. If the camera cannot provide 1280x720, recording uses the native size and notes that in `camera_errors`. Codec preference is H.264 (`avc1`), then `mp4v`.

Retention: delete session videos older than 30 days. Never delete early for space. If free disk space drops under about 5 GB, warn in the window and keep recording.

## Privacy and network

FocusCam has no telemetry and never uploads frames, videos, features, ActivityWatch dumps, or JSON. Models download once at setup. Detection runs locally on CPU.

## Phase 3 plan (not built yet)

`focuscam/phase3/train.py` is a stub. The later trainer should:

1. Load feature windows and local ActivityWatch dumps.
2. Treat session start until the first `slipped` mark as focused.
3. Treat `slipped` until `back_to_focus` as not focused.
4. If there is no `back_to_focus` after a slip, exclude the rest of the session as unknown.
5. Treat `away_from_desk` and distracting-app spans as not focused.
6. Train a small gradient-boosting model on webcam features plus ActivityWatch signals.
7. Evaluate on held-out days.

No model is trained in this phase.

## Developer checks

```bat
.venv\Scripts\python -m pytest
.venv\Scripts\python -m focuscam --self-test
.venv\Scripts\python -m focuscam --demo-synthetic
```

Downloaded model files, `.venv`, `videos/`, `data/`, `*.mp4`, and local caches stay out of git.
