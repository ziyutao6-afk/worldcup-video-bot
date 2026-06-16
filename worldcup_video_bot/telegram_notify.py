from __future__ import annotations

import argparse
import logging
import os
import time
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "worldcup_video_bot" / "config.yaml"


def load_config(path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    import yaml

    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def build_review_message(
    candidate: dict[str, Any],
    highlights_path: Path | None,
    highlight_count: int,
) -> str:
    if candidate.get("type") == "live_score_change":
        old_score = candidate.get("old_score", "?")
        new_score = candidate.get("new_score", "?")
        detected_at = candidate.get("detected_at", "")
        url = candidate.get("url", "")
        return "\n".join(
            [
                "⚽ 检测到进球/比分变化",
                "",
                f"原直播链接：{url}",
                f"比分变化：{old_score} → {new_score}",
                f"检测时间：{detected_at}",
                f"视频片段路径：{highlights_path if highlights_path else 'not generated'}",
                "",
                "版权提醒：请确认拥有发布权后再发布到 X。",
            ]
        )

    title = candidate.get("title", "Untitled video")
    url = candidate.get("url", "")
    source = candidate.get("source", "")
    suggestion = f"{title}\n\nWatch the full authorized source: {url}\n\n#WorldCup #Football"
    return "\n".join(
        [
            "World Cup video review",
            "",
            f"Original title: {title}",
            f"Original URL: {url}",
            f"Source: {source}",
            f"Detected highlight moments: {highlight_count}",
            f"Edited video path: {highlights_path if highlights_path else 'not generated'}",
            "",
            "Suggested X copy:",
            suggestion,
            "",
            "Copyright reminder: please confirm you have the right to use this video before posting.",
        ]
    )


def print_review(message: str) -> None:
    separator = "=" * 72
    print(f"\n{separator}\n{message}\n{separator}\n")


def telegram_session(use_env_proxy: bool):
    import requests

    session = requests.Session()
    session.trust_env = use_env_proxy
    return session


def send_telegram_text(token: str, chat_id: str, text: str, use_env_proxy: bool = False) -> bool:
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        response = telegram_session(use_env_proxy).post(
            url,
            data={"chat_id": chat_id, "text": text},
            timeout=30,
        )
    except Exception as exc:  # noqa: BLE001
        logging.error("Telegram text send failed due to a network error: %s", exc.__class__.__name__)
        return False
    if response.ok:
        return True
    logging.error("Telegram text send failed with HTTP %s: %s", response.status_code, response.text[:300])
    return False


def send_telegram_video(token: str, chat_id: str, video_path: Path, caption: str, use_env_proxy: bool = False) -> bool:
    url = f"https://api.telegram.org/bot{token}/sendVideo"
    for attempt in range(1, 4):
        try:
            with video_path.open("rb") as handle:
                response = telegram_session(use_env_proxy).post(
                    url,
                    data={"chat_id": chat_id, "caption": caption[:1024]},
                    files={"video": handle},
                    timeout=180,
                )
        except Exception as exc:  # noqa: BLE001
            logging.warning(
                "Telegram video send attempt %s failed due to a network error: %s",
                attempt,
                exc.__class__.__name__,
            )
            time.sleep(attempt * 2)
            continue
        if response.ok:
            return True
        logging.warning(
            "Telegram video send attempt %s failed with HTTP %s: %s",
            attempt,
            response.status_code,
            response.text[:300],
        )
        time.sleep(attempt * 2)
    return False


def send_review(
    candidate: dict[str, Any],
    highlights_path: Path | None,
    highlight_count: int,
    config: dict[str, Any] | None = None,
    dry_run: bool | None = None,
) -> bool:
    try:
        from dotenv import load_dotenv

        load_dotenv(dotenv_path=ROOT / ".env")
    except ImportError:
        logging.info("python-dotenv is not installed; reading Telegram variables from the environment only.")

    config = config or load_config()
    dry_run = bool(config.get("dry_run", True)) if dry_run is None else dry_run
    telegram_config = config.get("telegram", {}) or {}
    use_env_proxy = bool(telegram_config.get("use_env_proxy", False))
    message = build_review_message(candidate, highlights_path, highlight_count)

    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    if dry_run or not telegram_config.get("enabled", True) or not token or not chat_id:
        if dry_run:
            logging.info("DRY_RUN=true; printing Telegram review instead of sending.")
        elif not token or not chat_id:
            logging.info("Telegram credentials are missing; printing review content.")
        print_review(message)
        return True

    sent_video = False
    if telegram_config.get("send_video", True) and highlights_path and highlights_path.exists():
        sent_video = send_telegram_video(token, chat_id, highlights_path, message, use_env_proxy=use_env_proxy)
    if not sent_video:
        sent_text = send_telegram_text(token, chat_id, message, use_env_proxy=use_env_proxy)
        if sent_text:
            logging.info("Telegram review text sent.")
        return sent_text
    logging.info("Telegram review video sent.")
    return True


def send_live_score_review(
    event: dict[str, Any],
    stream_url: str,
    clip_path: Path | None,
    config: dict[str, Any] | None = None,
    dry_run: bool | None = None,
) -> bool:
    candidate = {
        "type": "live_score_change",
        "url": stream_url,
        "old_score": event.get("old_score", "?"),
        "new_score": event.get("new_score", "?"),
        "detected_at": event.get("detected_at") or event.get("timestamp", ""),
        "source": "live_stream",
    }
    return send_review(candidate, clip_path, 1, config=config, dry_run=dry_run)


def main() -> int:
    parser = argparse.ArgumentParser(description="Send or print a Telegram review message.")
    parser.add_argument("--title", default="Untitled video")
    parser.add_argument("--url", default="")
    parser.add_argument("--source", default="")
    parser.add_argument("--highlights", type=Path, default=None)
    parser.add_argument("--highlight-count", type=int, default=0)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    candidate = {"title": args.title, "url": args.url, "source": args.source}
    ok = send_review(candidate, args.highlights, args.highlight_count, load_config(args.config), dry_run=args.dry_run)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
