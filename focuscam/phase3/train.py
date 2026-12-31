"""Phase 3 stub: train a personal focus classifier later.

Plan
----
1. Read per-session feature windows from
   FocusCam\\data\\<date>\\<session_id>.features.jsonl and the local
   ActivityWatch dump <session_id>.aw.json. Do not read window titles from
   focus-vision.json; that file only has non-sensitive summaries.
2. Labeling plan:
   - Windows between a focus_start press and the next slipped press are
     focused.
   - Windows after slipped, during distracting_app_spans, and during
     away_from_desk are not focused.
3. Train a small gradient-boosting model on the raw webcam features plus
   ActivityWatch distracting/AFK signals.
4. Evaluate on held-out days, never on random windows from the same day.
5. Write metrics next to the model file. Do not upload videos, features, or
   ActivityWatch dumps.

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
