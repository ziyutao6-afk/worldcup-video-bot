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


def load_config(path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    import yaml

    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def find_downloaded_file(download_dir: Path, before: set[Path]) -> Path | None:
    after = {path for path in download_dir.glob("*") if path.is_file()}
    new_files = sorted(after - before, key=lambda path: path.stat().st_mtime, reverse=True)
    for path in new_files:
        if path.suffix.lower() in {".mp4", ".mkv", ".webm", ".mov"}:
            return path
    return new_files[0] if new_files else None


def download_video(
    url: str,
    config: dict[str, Any] | None = None,
    cookies: Path | None = None,
) -> Path | None:
    config = config or load_config()
    download_dir = ROOT / str(config.get("download_dir", "worldcup_video_bot/videos"))
    download_dir.mkdir(parents=True, exist_ok=True)
    before = {path for path in download_dir.glob("*") if path.is_file()}
    output_template = str(download_dir / "%(upload_date>%Y%m%d|NA)s_%(id)s_%(title).80s.%(ext)s")
    yt_dlp_path = shutil.which("yt-dlp")
    yt_dlp_command = [yt_dlp_path] if yt_dlp_path else [sys.executable, "-m", "yt_dlp"]
    cache_dir = ROOT / "worldcup_video_bot" / "state" / "yt_dlp_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    download_format = str(config.get("download_format", "bestvideo*+bestaudio/best"))
    format_sort = str(config.get("download_format_sort", "res,fps"))

    command = [
        *yt_dlp_command,
        "-f",
        download_format,
        "-S",
        format_sort,
        "--cache-dir",
        str(cache_dir),
        "--extractor-args",
        "youtube:player_client=ios,android,web",
        "--no-part",
        "--restrict-filenames",
        "-o",
        output_template,
        url,
    ]
    if cookies:
        command.extend(["--cookies", str(cookies)])

    logging.info("Downloading video: %s", url)
    try:
        result = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
    except FileNotFoundError:
        logging.error("yt-dlp is not installed. Install dependencies first.")
        return None

    if result.returncode != 0:
        logging.error("Download failed for %s: %s", url, result.stderr.strip())
        return None

    downloaded = find_downloaded_file(download_dir, before)
    if downloaded:
        logging.info("Downloaded to %s", downloaded)
    else:
        logging.warning("yt-dlp finished but no new file was detected in %s", download_dir)
    return downloaded


def main() -> int:
    parser = argparse.ArgumentParser(description="Download one public video with yt-dlp.")
    parser.add_argument("url", nargs="?", help="Video URL to download")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--cookies", type=Path, default=None, help="Optional cookies.txt path")
    args = parser.parse_args()

    if not args.url:
        parser.print_help()
        return 0

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    path = download_video(args.url, load_config(args.config), cookies=args.cookies)
    print(json.dumps({"path": str(path) if path else None}, ensure_ascii=False))
    return 0 if path else 1


if __name__ == "__main__":
    raise SystemExit(main())
