from __future__ import annotations

import argparse
import logging
import sys
import threading
from pathlib import Path
from typing import Any

import yaml

try:
    from live_clip_maker import HIGHLIGHTS_DIR, LIVE_BUFFER_DIR, make_live_goal_clip
    from live_stream_recorder import LiveStreamRecorder
    from score_ocr_detector import detect_score_events, parse_crop
    from telegram_notify import send_live_score_review
except ImportError:  # pragma: no cover
    from .live_clip_maker import HIGHLIGHTS_DIR, LIVE_BUFFER_DIR, make_live_goal_clip
    from .live_stream_recorder import LiveStreamRecorder
    from .score_ocr_detector import detect_score_events, parse_crop
    from .telegram_notify import send_live_score_review


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "worldcup_video_bot" / "config.yaml"
LOG_FILE = ROOT / "worldcup_video_bot" / "logs" / "live_score_bot.log"


def load_config(path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def configure_logging() -> None:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[
            logging.FileHandler(LOG_FILE, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )


def apply_overrides(config: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    live_config = config.setdefault("live_stream", {})
    highlight_config = config.setdefault("highlight", {})
    if args.url:
        live_config["url"] = args.url
    if args.crop:
        live_config["score_crop_region"] = args.crop
    if args.buffer_minutes:
        live_config["buffer_minutes"] = args.buffer_minutes
    if args.before:
        highlight_config["before_seconds"] = args.before
    if args.after:
        highlight_config["after_seconds"] = args.after
    if args.dry_run:
        config["dry_run"] = True
    return config


def run_live_score_bot(config: dict[str, Any], cookies: str | None = None, debug: bool = False) -> int:
    live_config = config.get("live_stream", {}) or {}
    highlight_config = config.get("highlight", {}) or {}
    if not live_config.get("enabled", True):
        logging.error("live_stream.enabled is false.")
        return 1
    url = str(live_config.get("url", "")).strip()
    if not url:
        logging.error("No live stream URL configured. Use --url.")
        return 1

    LIVE_BUFFER_DIR.mkdir(parents=True, exist_ok=True)
    HIGHLIGHTS_DIR.mkdir(parents=True, exist_ok=True)

    segment_seconds = int(live_config.get("segment_seconds", 10) or 10)
    buffer_minutes = int(live_config.get("buffer_minutes", 10) or 10)
    interval = int(live_config.get("screenshot_interval_seconds", 2) or 2)
    crop = live_config.get("score_crop_region", {}) or {"x": 0, "y": 0, "w": 500, "h": 120}
    before = int(highlight_config.get("before_seconds", 30) or 30)
    after = int(highlight_config.get("after_seconds", 30) or 30)
    min_confidence = float(highlight_config.get("min_score_confidence", 0.6) or 0.6)
    dry_run = bool(config.get("dry_run", True))

    logging.info("Live score bot starting. DRY_RUN=%s URL=%s", dry_run, url)
    logging.info("Using cookies: %s", cookies)
    recorder_instance = LiveStreamRecorder(
        url=url,
        buffer_dir=LIVE_BUFFER_DIR,
        segment_seconds=segment_seconds,
        buffer_minutes=buffer_minutes,
        cookies_file=cookies,
        debug=debug,
    )
    if debug:
        return 0 if recorder_instance.debug_probe() else 1

    stop_event = threading.Event()
    recorder = threading.Thread(
        target=recorder_instance.run,
        kwargs={"stop_event": stop_event},
        daemon=True,
    )
    recorder.start()

    try:
        for event in detect_score_events(LIVE_BUFFER_DIR, crop, interval, min_confidence):
            clip_path = make_live_goal_clip(event, LIVE_BUFFER_DIR, HIGHLIGHTS_DIR, before, after, segment_seconds)
            send_live_score_review(event, url, clip_path, config=config, dry_run=dry_run)
    except KeyboardInterrupt:
        logging.info("Stopping live score bot.")
    finally:
        stop_event.set()
        recorder.join(timeout=10)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Monitor a user-provided live stream for score changes and send Telegram review clips.")
    parser.add_argument("--url", default=None, help="User-provided live stream URL")
    parser.add_argument("--crop", type=parse_crop, default=None, help='Scoreboard crop region as "x,y,w,h"')
    parser.add_argument("--buffer-minutes", type=int, default=None)
    parser.add_argument("--before", type=int, default=None)
    parser.add_argument("--after", type=int, default=None)
    parser.add_argument("--cookies", help="Path to cookies.txt exported from browser")
    parser.add_argument("--debug", action="store_true", help="Probe stream/cookie access and exit")
    parser.add_argument("--dry-run", action="store_true", help="Force dry run mode")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = parser.parse_args()

    configure_logging()
    config = apply_overrides(load_config(args.config), args)
    logging.info("Using cookies: %s", args.cookies)
    return run_live_score_bot(config, cookies=args.cookies, debug=args.debug)


if __name__ == "__main__":
    raise SystemExit(main())
