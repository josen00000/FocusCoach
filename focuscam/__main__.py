"""FocusCam command line."""

from __future__ import annotations

import argparse
import sys

from focuscam.config import load_config
from focuscam.demo import run_demo
from focuscam.download_models import main as download_main
from focuscam.selftest import run_self_test


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="FocusCam local webcam focus tracker")
    parser.add_argument("--config", default=None, help="Optional config.json path")
    parser.add_argument("--self-test", action="store_true", help="Run a headless synthetic self-test")
    parser.add_argument("--video", default=None, help="Optional sample video for --self-test")
    parser.add_argument("--demo", action="store_true", help="Run a guided demo session")
    parser.add_argument("--demo-synthetic", action="store_true", help="Run the demo script without a webcam")
    parser.add_argument("--download-models", action="store_true", help="Download MediaPipe models")
    parser.add_argument("--yolo", action="store_true", help="With --download-models, also fetch YOLO11n")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.download_models:
        extra = ["--yolo"] if args.yolo else []
        if args.config:
            extra.extend(["--config", args.config])
        return download_main(extra)
    if args.self_test:
        return run_self_test(args.config, args.video)
    cfg = load_config(args.config)
    if args.demo or args.demo_synthetic:
        return run_demo(cfg, headless=args.demo_synthetic)
    from focuscam.ui import FocusCamApp

    FocusCamApp(cfg).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
