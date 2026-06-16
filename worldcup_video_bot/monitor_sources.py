from __future__ import annotations

import argparse
import json
import logging
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "worldcup_video_bot" / "config.yaml"
DEFAULT_SOURCES = ROOT / "worldcup_video_bot" / "sources.yaml"


def load_yaml(path: Path) -> dict[str, Any]:
    import yaml

    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    return data


def ensure_state_file(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text("[]", encoding="utf-8")


def load_seen_urls(path: Path) -> set[str]:
    ensure_state_file(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        logging.warning("State file is not valid JSON, treating it as empty: %s", path)
        return set()
    if isinstance(data, list):
        return {str(item) for item in data}
    if isinstance(data, dict):
        return {str(item) for item in data.get("seen_urls", [])}
    return set()


def save_seen_urls(path: Path, seen_urls: set[str]) -> None:
    ensure_state_file(path)
    path.write_text(json.dumps(sorted(seen_urls), indent=2), encoding="utf-8")


def mark_seen(path: Path, url: str) -> None:
    seen = load_seen_urls(path)
    seen.add(url)
    save_seen_urls(path, seen)


def keyword_matches(candidate: dict[str, Any], keywords: list[str]) -> bool:
    if not keywords:
        return True
    haystack = " ".join(
        str(candidate.get(key, ""))
        for key in ("title", "url", "source", "description", "summary")
    ).lower()
    return any(keyword.lower() in haystack for keyword in keywords)


def duration_allowed(candidate: dict[str, Any], config: dict[str, Any]) -> bool:
    duration = candidate.get("duration")
    if duration in (None, "", 0):
        return True
    try:
        seconds = int(float(duration))
    except (TypeError, ValueError):
        return True
    minimum = int(config.get("min_video_duration_seconds", 0) or 0)
    maximum = int(config.get("max_video_duration_seconds", 0) or 0)
    if minimum and seconds < minimum:
        return False
    if maximum and seconds > maximum:
        return False
    return True


def is_live_entry(entry: dict[str, Any]) -> bool:
    live_status = str(entry.get("live_status", "")).lower()
    if live_status in {"is_live", "is_upcoming", "was_live"}:
        return True
    if entry.get("is_live") is True:
        return True
    title = str(entry.get("title", "")).lower()
    return " live " in f" {title} " or title.startswith("live:")


def run_yt_dlp_flat(url: str, max_items: int, cookies: Path | None = None) -> list[dict[str, Any]]:
    yt_dlp_command = [shutil.which("yt-dlp") or sys.executable, "-m", "yt_dlp"]
    if shutil.which("yt-dlp"):
        yt_dlp_command = [shutil.which("yt-dlp") or "yt-dlp"]
    cache_dir = ROOT / "worldcup_video_bot" / "state" / "yt_dlp_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    command = [
        *yt_dlp_command,
        "--dump-json",
        "--flat-playlist",
        "--no-warnings",
        "--cache-dir",
        str(cache_dir),
        "--playlist-end",
        str(max_items),
        url,
    ]
    if cookies:
        command.extend(["--cookies", str(cookies)])

    try:
        result = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
    except FileNotFoundError:
        logging.error("yt-dlp is not installed. Install it with pip install -r requirements.txt")
        return []

    if result.returncode != 0:
        logging.warning("yt-dlp flat scan failed for %s: %s", url, result.stderr.strip())
        return []

    entries: list[dict[str, Any]] = []
    for line in result.stdout.splitlines():
        if not line.strip():
            continue
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            logging.debug("Ignoring non-JSON yt-dlp output line: %s", line[:120])
    return entries


def normalize_video_url(entry: dict[str, Any]) -> str:
    webpage_url = entry.get("webpage_url") or entry.get("url") or ""
    if str(webpage_url).startswith("http"):
        return str(webpage_url)
    video_id = entry.get("id")
    if video_id:
        return f"https://www.youtube.com/watch?v={video_id}"
    return str(webpage_url)


def scan_video_page_sources(
    sources: dict[str, Any],
    config: dict[str, Any],
    seen_urls: set[str],
    cookies: Path | None = None,
) -> list[dict[str, Any]]:
    max_videos = int(config.get("max_videos_per_run", 3) or 3)
    scan_limit = max(max_videos * 6, 12)
    keywords = [str(item) for item in sources.get("keywords", [])]
    candidates: list[dict[str, Any]] = []

    source_groups = [
        ("youtube_channels", sources.get("youtube_channels", []) or []),
        ("playlists", sources.get("playlists", []) or []),
        ("instagram_accounts", sources.get("instagram_accounts", []) or []),
    ]
    for group_name, items in source_groups:
        for source in items:
            source_name = str(source.get("name", group_name))
            source_url = str(source.get("url", "")).strip()
            if not source_url:
                continue
            for entry in run_yt_dlp_flat(source_url, scan_limit, cookies=cookies):
                if is_live_entry(entry):
                    continue
                url = normalize_video_url(entry)
                candidate = {
                    "title": entry.get("title") or "Untitled video",
                    "url": url,
                    "source": source_name,
                    "source_type": group_name,
                    "upload_date": entry.get("upload_date") or entry.get("release_date"),
                    "duration": entry.get("duration"),
                }
                if url in seen_urls:
                    continue
                if not keyword_matches(candidate, keywords):
                    continue
                if not duration_allowed(candidate, config):
                    continue
                candidates.append(candidate)
                if len(candidates) >= max_videos:
                    return candidates
    return candidates


def scan_rss_sources(
    sources: dict[str, Any],
    config: dict[str, Any],
    seen_urls: set[str],
) -> list[dict[str, Any]]:
    try:
        import feedparser
    except ImportError:
        logging.error("feedparser is not installed. Install it with pip install -r requirements.txt")
        return []

    max_videos = int(config.get("max_videos_per_run", 3) or 3)
    keywords = [str(item) for item in sources.get("keywords", [])]
    candidates: list[dict[str, Any]] = []
    for source in sources.get("rss_feeds", []) or []:
        source_name = str(source.get("name", "rss"))
        source_url = str(source.get("url", "")).strip()
        if not source_url:
            continue
        parsed = feedparser.parse(source_url)
        if parsed.bozo:
            logging.warning("RSS parse warning for %s: %s", source_url, parsed.bozo_exception)
        for entry in parsed.entries:
            url = str(entry.get("link", "")).strip()
            if not url or url in seen_urls:
                continue
            candidate = {
                "title": entry.get("title") or "Untitled RSS item",
                "url": url,
                "source": source_name,
                "upload_date": entry.get("published") or entry.get("updated"),
                "duration": None,
                "summary": entry.get("summary", ""),
            }
            if not keyword_matches(candidate, keywords):
                continue
            candidates.append(candidate)
            if len(candidates) >= max_videos:
                return candidates
    return candidates


def find_new_videos(
    config_path: Path = DEFAULT_CONFIG,
    sources_path: Path = DEFAULT_SOURCES,
    cookies: Path | None = None,
) -> list[dict[str, Any]]:
    config = load_yaml(config_path)
    sources = load_yaml(sources_path)
    state_file = ROOT / str(config.get("state_file", "worldcup_video_bot/state/seen_urls.json"))
    seen_urls = load_seen_urls(state_file)

    candidates: list[dict[str, Any]] = []
    candidates.extend(scan_video_page_sources(sources, config, seen_urls, cookies=cookies))
    if len(candidates) < int(config.get("max_videos_per_run", 3) or 3):
        rss_candidates = scan_rss_sources(sources, config, seen_urls)
        existing = {item["url"] for item in candidates}
        candidates.extend(item for item in rss_candidates if item["url"] not in existing)

    return candidates[: int(config.get("max_videos_per_run", 3) or 3)]


def main() -> int:
    parser = argparse.ArgumentParser(description="Find new public World Cup-related video candidates.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--sources", type=Path, default=DEFAULT_SOURCES)
    parser.add_argument("--cookies", type=Path, default=None)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    candidates = find_new_videos(args.config, args.sources, cookies=args.cookies)
    print(json.dumps(candidates, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
