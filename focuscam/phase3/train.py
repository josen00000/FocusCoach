"""Phase 3 stub: train a personal focus classifier later.

Plan
----
1. Read windows and labels from focus-vision.json.
2. Join each session to the matching Jarvis survey in focus-sessions.json
   and to ActivityWatch app blocks by timestamp. The coaching bot already
   does a similar nightly join; this trainer stays local.
3. Turn each labeled window into a feature row:
   head_movement_rate, blink_rate, gaze_jump_count, fidget_motion_energy,
   seconds_per_state, plus the survey fields Josen wants to keep.
4. Train a small classifier such as logistic regression or gradient boosting
   on Josen's own labels. Looking away while thinking is not automatically a
   slip; the labels decide that.
5. Evaluate on held-out sessions, never on random windows from the same
   session, so the score reflects a new day's webcam behavior.
6. Compare that personal model with a DAiSEE-style engagement baseline that
   maps facial cues onto the four DAiSEE engagement levels
   (very low, low, high, very high) and then onto focused vs not focused.
7. Write metrics next to the model file. Do not upload clips or features.

This module raises until Phase 3 is scheduled.
"""

from __future__ import annotations


def train(*_args, **_kwargs):
    raise NotImplementedError(
        "Phase 3 is not implemented yet. See focuscam/phase3/train.py and the README."
    )


def evaluate_against_daisee_baseline(*_args, **_kwargs):
    raise NotImplementedError(
        "Phase 3 evaluation is not implemented yet. See the README plan."
    )


if __name__ == "__main__":
    train()
