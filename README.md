# FocusCam

FocusCam is a local Windows webcam tracker for Josen's 45-minute focus sessions. It watches head pose, gaze, blinks, a visible phone, and whether anyone is still at the desk. It writes one file for the nightly coaching bot:

`C:\Users\josen\Josenfile\Jarvis\focus-vision.json`

Looking away while thinking is logged as an observable state. Phase 1 records those states and time-window features. A later personal model can learn from Josen's own labels which of those moments were real slips.

The camera is on only during a session. A small always-on-top window shows a red dot while the camera is open.

This repository is the FocusCoach home for that tracker. Short Windows steps are also in `START-HERE.txt`.

## Hardware status

Phase 1 unit tests and the synthetic self-test can run on a machine with no webcam. The code is **untested on real Windows hardware**. Webcam capture, 1280x720 requests, H.264 session video, global hotkeys, MP4 writing, disk-space warnings, and `setup.bat` still need a first run on the PC.

## Setup

1. Clone this repository onto the Windows PC, for example:

```bat
git clone https://github.com/josen00000/FocusCoach.git
cd FocusCoach
```

2. Double-click `setup.bat`.
3. If Windows asks, allow the script to run. Setup looks for Python 3.11 or 3.12, creates `.venv`, installs the pinned packages, downloads the models into `models\`, writes `config.json`, and puts a **FocusCam** shortcut on the desktop.
4. Run a first check:

```bat
run.bat --self-test
```

That check uses synthetic detector output and does not need the webcam. If the models are present, it also runs the real detectors on one blank frame. It should end with `Self-test passed`.

Optional YOLO backend (off by default):

```bat
.venv\Scripts\pip install -r requirements-yolo.txt
.venv\Scripts\python -m focuscam --download-models --yolo
```

Then set `"detector_backend": "yolo"` in `config.json`. Ultralytics YOLO is **AGPL-3.0**. The default MediaPipe backend does not use YOLO.

## First test session

1. Double-click the FocusCam shortcut, or run `run.bat`.
2. Click **Start**. The red dot means the camera is on.
3. Look at the center of the screen for about 5 seconds. FocusCam saves only the baseline angles, not a face photo.
4. Work as usual, or run the guided check:

```bat
run.bat --demo
```

The demo asks you to look away, hold up a phone, leave the chair, close your eyes, and press `Ctrl+Shift+L` once, then prints the detected timeline.

5. Click **Stop**, or press `Ctrl+Shift+F`. The camera turns off and the session is appended to `focus-vision.json`.

Hotkeys:

- `Ctrl+Shift+F` start or stop
- `Ctrl+Shift+L` mark that you noticed you lost focus

Press `Ctrl+Shift+L` only when you notice a slip. FocusCam never asks a question and never needs a key while you are focused. `Ctrl+Shift+N` is an alias for the same lost-focus mark. The old `Ctrl+Shift+Y` focused prompt is gone.

## What each state means

| State | Meaning |
| --- | --- |
| `focused_on_screen` | A face is visible and head/gaze are near the calibrated screen-center baseline. |
| `looking_away` | Head or gaze moved off that baseline, **or** the face disappeared while a person is still in frame. Reading notes or the keyboard often lands here. |
| `phone_visible` | The object detector saw a cell phone. |
| `away_from_desk` | Neither a face nor a person was seen for about 7 seconds. A missing face with a person still in frame is `looking_away`. |
| `eyes_closed` | Both eyes stayed closed longer than a blink (about 1 second), then the state held. |
| `unknown` | The camera failed, or there was not enough information to classify the moment. |

States change only after a hold time so they do not flicker: about 2.5 seconds for most states, about 7 seconds for `away_from_desk`. Short blinks under about 1 second stay ignored.

These thresholds live in `config.json`.

## Time-window features

Every 10 seconds and every 30 seconds FocusCam writes:

- `head_movement_rate`
- `blink_rate`
- `gaze_jump_count`
- `fidget_motion_energy`
- `seconds_per_state`

A missing measurement is `null` or `unknown`, never `0`. A real zero, such as no blinks in a window that did see a face, stays `0`.

## `focus-vision.json` contract

FocusCam owns only this file. It never writes `focus-sessions.json`, `habit-checkins.json`, or `habit-status.js`. Writes go to a temp file and then rename, so a reader never sees half a file.

Timestamps are ISO-8601 with the America/Chicago offset, for example `2026-12-31T09:00:00.000-06:00`.

```json
{
  "version": 1,
  "sessions": [
    {
      "session_id": "jarvis-session-id-or-focuscam-id",
      "started_at": "2026-12-31T09:00:00.000-06:00",
      "ended_at": "2026-12-31T09:45:00.000-06:00",
      "calibration": {
        "yaw": 1.2,
        "pitch": -3.4,
        "roll": 0.1,
        "gaze_x": 0.02,
        "gaze_y": -0.01,
        "calibrated_at": "2026-12-31T09:00:05.000-06:00"
      },
      "timeline": [
        {
          "start": "2026-12-31T09:00:05.000-06:00",
          "end": "2026-12-31T09:12:00.000-06:00",
          "state": "focused_on_screen"
        }
      ],
      "windows": [
        {
          "start": "2026-12-31T09:00:05.000-06:00",
          "end": "2026-12-31T09:00:15.000-06:00",
          "window_seconds": 10,
          "head_movement_rate": 4.2,
          "blink_rate": 0.3,
          "gaze_jump_count": 2,
          "fidget_motion_energy": 1.1,
          "seconds_per_state": {
            "focused_on_screen": 8.0,
            "looking_away": 2.0,
            "phone_visible": 0.0,
            "away_from_desk": 0.0,
            "eyes_closed": 0.0,
            "unknown": 0.0
          }
        }
      ],
      "clips": [
        {
          "start": "2026-12-31T09:11:50.000-06:00",
          "end": "2026-12-31T09:12:20.000-06:00",
          "trigger_state": "looking_away",
          "file": null
        }
      ],
      "labels": [
        {
          "type": "lost_focus",
          "t": "2026-12-31T09:20:00.000-06:00",
          "video_offset_seconds": 1200.0,
          "state_at_press": "looking_away"
        }
      ],
      "camera_errors": [],
      "video": {
        "file": "C:\\Users\\josen\\Josenfile\\FocusCam\\videos\\2026-12-31\\jarvis-session-id-or-focuscam-id.mp4",
        "width": 1280,
        "height": 720,
        "fps": 10,
        "codec": "avc1",
        "started_at": "2026-12-31T09:00:00.120-06:00",
        "frame_count": 27000
      }
    }
  ]
}
```

When a session ends, FocusCam tries to replace its own id with the Jarvis id from `focus-sessions.json` whose `[started_at, ended_at]` overlaps this session the most. If `focus-active.json` already supplied a `session_id`, that id is used from the start.

`video.started_at` is the wall-clock time of the first recorded frame, so timeline and window timestamps can be lined up with video time. If recording fails, `video` is `null` and `camera_errors` stores the reason.

The nightly bot can line this file up with ActivityWatch and the Jarvis survey. The bot never needs to open the videos.

## `focus-active.json` contract for Jarvis

Jarvis does not write this file yet. FocusCam watches:

`C:\Users\josen\Josenfile\Jarvis\focus-active.json`

**While a session is running**, Jarvis should write:

```json
{
  "session_id": "the-same-id-later-stored-in-focus-sessions.json",
  "started_at": "2026-12-31T09:00:00.000-06:00",
  "planned_minutes": 45
}
```

**When the session ends**, Jarvis should either delete the file or write:

```json
{
  "active": false
}
```

FocusCam polls about once a second. A new file, or a file whose `active` is not `false` and that has `session_id` or `started_at`, starts the camera. Deleting the file, or writing `{"active": false}`, stops the camera. Manual Start/Stop and the hotkey still work if the signal file is absent.

Write the file atomically (temp file plus rename), the same way FocusCam writes `focus-vision.json`.

## Session video

While a session runs, FocusCam saves the whole session as one MP4 with **no audio**. It asks the camera for 1280x720 at 10 fps. Live analysis still uses the full camera frames. If the camera cannot provide 1280x720, FocusCam records at the camera's native size and notes that in `camera_errors`.

FocusCam tries H.264 (`avc1`) first, then falls back to `mp4v`, and stores the codec that was used.

Videos live outside the Jarvis folder:

`C:\Users\josen\Josenfile\FocusCam\videos\<YYYY-MM-DD>\<session_id>.mp4`

The folder comes from `videos_dir` in `config.json`.

Retention:

- delete session videos older than 30 days (`video_retention_days`)
- never delete a video early to free space
- if free disk space drops under about 5 GB, show a warning in the window and log it, and keep recording

## Lost-focus markers and the hotkey

Lost-focus moments stay in the session record as markers in `clips`, even when short clip files are off. Each marker has `start`, `end`, `trigger_state`, and `file` (`null` unless short clips are enabled).

Press `Ctrl+Shift+L` when you notice you have lost focus. Each accepted press appends:

```json
{
  "type": "lost_focus",
  "t": "2026-12-31T09:20:00.000-06:00",
  "video_offset_seconds": 1200.0,
  "state_at_press": "looking_away"
}
```

The window shows a brief "Lost focus marked" line. There is no sound and no popup that steals focus. Presses within 3 seconds of the previous accepted press are ignored.

Short clip files stay available behind `"save_clips": true`. The default is `false` because the full session video already covers those moments. If you turn clips back on, FocusCam still writes the old 480x270 no-audio clips under `clips_dir` and still applies the 14-day / 2 GB clip limits.

## Optional labels

Random in-session "Focused right now?" prompts are off. `labels.mode` stays `"off"`. The later personal model uses the lost-focus presses instead.

## Privacy and network

FocusCam itself has no telemetry and never uploads frames, videos, clips, or JSON.

Models download once at setup into `models\`. After that, detection runs locally on CPU.

MediaPipe's published Python wheels may send usage metrics to Google (task name, timings, version), not the camera images. There is no official in-app switch. After setup has downloaded the models, you can block the venv interpreter:

```powershell
New-NetFirewallRule -DisplayName "FocusCam block venv python" -Direction Outbound -Program "C:\path\to\FocusCam\.venv\Scripts\python.exe" -Action Block
```

Use the real FocusCam folder path. Blocking before the model download will make setup fail. A refused connection is better than a silent drop, because MediaPipe may wait on the upload when a session closes.

If you enable YOLO, FocusCam sets Ultralytics `sync=False` so that package does not send analytics.

## Known limits

- Reading paper notes or looking at the keyboard often looks like `looking_away`.
- Glasses glare and dim light hide the eyes and the face.
- A small or partly hidden phone can be missed, especially with the default EfficientDet-Lite2 model.
- Head pose is a screen-center baseline, not a full gaze tracker. A second monitor off to the side will look like looking away until you recalibrate by starting a new session while facing that screen.
- The first 2-3 seconds of a session can stay `unknown` while the smoother waits.

## Phase 3 plan (not built yet)

`focuscam/phase3/train.py` is a stub. The later trainer should:

1. Load windows, video metadata, and lost-focus labels from `focus-vision.json`.
2. Join Jarvis surveys from `focus-sessions.json` and ActivityWatch blocks by time.
3. Treat each `Ctrl+Shift+L` press as a mark that the stretch before it was not focused. The default lookback is 60 seconds (`lost_focus_lookback_seconds`). The drift likely started before Josen noticed, so the trainer should search lookback windows rather than treating the press instant as the exact start.
4. Treat stretches at least 5 minutes away from any press, in sessions where the survey says focused, as focused candidates.
5. Train a small classifier, such as logistic regression or gradient boosting, on those labels.
6. Evaluate on held-out **sessions**, not random windows from the same session.
7. Compare that personal model with a DAiSEE-style engagement baseline (very low / low / high / very high) mapped onto focused vs not focused.

No model is trained in this phase.

## Developer checks

```bat
.venv\Scripts\python -m pytest
.venv\Scripts\python -m focuscam --self-test
.venv\Scripts\python -m focuscam --demo-synthetic
```

CI can run the tests and the self-test with no webcam.

Downloaded model files, `.venv`, `videos/`, `clips/`, `*.mp4`, and local caches stay out of git. Setup downloads the models into `models\` on the PC.
