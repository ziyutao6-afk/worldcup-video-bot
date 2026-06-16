from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path
from typing import Any

try:
    from clip_maker import make_clips
    from download_video import download_video
    from highlight_detector import detect_highlights
    from monitor_sources import DEFAULT_CONFIG, DEFAULT_SOURCES, find_new_videos, mark_seen
    from telegram_notify import send_review
except ImportError:  # pragma: no cover
    from .clip_maker import make_clips
    from .download_video import download_video
    from .highlight_detector import detect_highlights
    from .monitor_sources import DEFAULT_CONFIG, DEFAULT_SOURCES, find_new_videos, mark_seen
    from .telegram_notify import send_review


ROOT = Path(__file__).resolve().parent.parent
LOG_FILE = ROOT / "worldcup_video_bot" / "logs" / "run.log"


def load_config(path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    import yaml

    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def ensure_directories(config: dict[str, Any]) -> None:
    for key in ("download_dir", "clips_dir", "highlights_dir"):
        directory = ROOT / str(config.get(key))
        directory.mkdir(parents=True, exist_ok=True)
    state_file = ROOT / str(config.get("state_file", "worldcup_video_bot/state/seen_urls.json"))
    state_file.parent.mkdir(parents=True, exist_ok=True)
    if not state_file.exists():
        state_file.write_text("[]", encoding="utf-8")
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)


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


def process_candidate(
    candidate: dict[str, Any],
    config: dict[str, Any],
    cookies: Path | None,
    dry_run: bool,
) -> None:
    title = candidate.get("title", "Untitled video")
    state_file = ROOT / str(config.get("state_file", "worldcup_video_bot/state/seen_urls.json"))
    logging.info("Processing candidate: %s", title)

    if dry_run:
        logging.info("DRY_RUN=true; skipping download, detection, clipping, and Telegram send.")
        send_review(candidate, None, 0, config, dry_run=True)
        return

    video_path = download_video(str(candidate.get("url", "")), config, cookies=cookies)
    if not video_path:
        logging.warning("Skipping candidate after download failure: %s", title)
        return

    events_path = video_path.with_suffix(".highlight_events.json")
    events = detect_highlights(video_path, events_path)
    _clips, final_path = make_clips(video_path, events_path, config)
    if not final_path:
        logging.warning("No final highlights video generated for %s", title)

    send_review(candidate, final_path, len(events), config, dry_run=False)
    mark_seen(state_file, str(candidate.get("url", "")))


def run_once(config_path: Path, sources_path: Path, cookies: Path | None, dry_run_override: bool) -> None:
    config = load_config(config_path)
    if dry_run_override:
        config["dry_run"] = True
    ensure_directories(config)
    dry_run = bool(config.get("dry_run", True))
    logging.info("World Cup video bot run started. DRY_RUN=%s", dry_run)
    candidates = find_new_videos(config_path, sources_path, cookies=cookies)
    logging.info("Found %s new candidate(s).", len(candidates))
    for candidate in candidates:
        try:
            process_candidate(candidate, config, cookies, dry_run)
        except Exception as exc:  # noqa: BLE001
            logging.exception("Candidate failed and will be skipped: %s", exc)
    logging.info("World Cup video bot run finished.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Monitor public World Cup videos, make local clips, and send Telegram reviews.")
    parser.add_argument("--once", action="store_true", help="Run one scan and exit")
    parser.add_argument("--interval", type=int, default=0, help="Run forever, waiting this many seconds between scans")
    parser.add_argument("--cookies", type=Path, default=None, help="Optional cookies.txt path for yt-dlp")
    parser.add_argument("--dry-run", action="store_true", help="Force dry run mode")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--sources", type=Path, default=DEFAULT_SOURCES)
    args = parser.parse_args()

    configure_logging()
    if args.interval and not args.once:
        logging.info("Starting interval mode every %s seconds.", args.interval)
        while True:
            run_once(args.config, args.sources, args.cookies, args.dry_run)
            time.sleep(args.interval)
    else:
        run_once(args.config, args.sources, args.cookies, args.dry_run)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
