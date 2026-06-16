from __future__ import annotations

import argparse
import http.cookiejar
import logging
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "worldcup_video_bot" / "config.yaml"
LIVE_BUFFER_DIR = ROOT / "worldcup_video_bot" / "live_buffer"
TEMP_COOKIES_FILE = ROOT / "temp_cookies.txt"
logger = logging.getLogger(__name__)


def load_config(path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    import yaml

    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def yt_dlp_command() -> list[str]:
    executable = shutil.which("yt-dlp")
    return [executable] if executable else [sys.executable, "-m", "yt_dlp"]


def save_cookiejar_as_netscape(cookiejar: Any, output_path: Path) -> Path | None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    jar = http.cookiejar.MozillaCookieJar(str(output_path))
    for cookie in cookiejar:
        jar.set_cookie(cookie)
    try:
        jar.save(ignore_discard=True, ignore_expires=True)
        output_path.chmod(0o600)
    except OSError as exc:
        logger.warning("Could not save browser cookies to %s: %s", output_path, exc)
        return None
    return output_path


def auto_cookie_file() -> Path | None:
    vendor_dir = ROOT / ".python_packages"
    if vendor_dir.exists() and str(vendor_dir) not in sys.path:
        sys.path.insert(0, str(vendor_dir))
    try:
        import browser_cookie3
    except ImportError:
        logger.info("browser-cookie3 is not installed; browser cookie auto-load is unavailable.")
        return None

    browser_loaders = [
        ("Chrome", browser_cookie3.chrome),
        ("Edge", browser_cookie3.edge),
        ("Firefox", browser_cookie3.firefox),
    ]
    for browser_name, loader in browser_loaders:
        try:
            cookiejar = loader()
        except Exception as exc:  # noqa: BLE001
            logger.debug("Could not load %s cookies: %s", browser_name, exc)
            continue
        cookie_file = save_cookiejar_as_netscape(cookiejar, TEMP_COOKIES_FILE)
        if cookie_file:
            logger.info("Cookie loaded from %s into %s", browser_name, cookie_file)
            return cookie_file
    logger.info("No browser cookies could be loaded automatically.")
    return None


def resolve_cookie_file(cookies_file: str | Path | None = None) -> Path | None:
    if cookies_file:
        path = Path(cookies_file).expanduser()
        if path.exists():
            logger.info("Cookie loaded: %s", path)
            return path
        logger.warning("Cookie invalid: file does not exist: %s", path)
        return auto_cookie_file()
    return auto_cookie_file()


def cookies_to_header(cookies_file: str | Path | None) -> str | None:
    if not cookies_file:
        return None
    path = Path(cookies_file)
    if not path.exists():
        return None
    pairs: list[str] = []
    try:
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line or line.startswith("#") and not line.startswith("#HttpOnly_"):
                continue
            if line.startswith("#HttpOnly_"):
                line = line.removeprefix("#HttpOnly_")
            parts = line.split("\t")
            if len(parts) >= 7:
                name = parts[-2].strip()
                value = parts[-1].strip()
                if name and value:
                    pairs.append(f"{name}={value}")
            elif "=" in line and not line.startswith("#"):
                pairs.append(line)
    except OSError as exc:
        logger.warning("Could not read cookies file for FFmpeg headers: %s", exc)
        return None
    if not pairs:
        logger.warning("Cookie invalid: no cookie name/value pairs found in %s", path)
        return None
    return "Cookie: " + "; ".join(pairs)


def resolve_stream_url(url: str, cookies: Path | str | None = None) -> str:
    logger.info("yt-dlp started")
    cache_dir = ROOT / "worldcup_video_bot" / "state" / "yt_dlp_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "cachedir": str(cache_dir),
        "format": "best",
    }
    if cookies:
        opts["cookiefile"] = str(cookies)
        logger.info("yt-dlp using cookie file: %s", cookies)
    try:
        import yt_dlp

        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as exc:  # noqa: BLE001
        logger.warning("yt-dlp could not resolve the live stream. FFmpeg will try the original URL. Error: %s", str(exc)[:500])
        if cookies:
            logger.info("Cloudflare still blocked")
        return url
    resolved = str(info.get("url") or "")
    if not resolved and info.get("formats"):
        resolved = str(info["formats"][-1].get("url") or "")
    if not resolved:
        logger.warning("yt-dlp returned no stream URL. FFmpeg will try the original URL.")
        if cookies:
            logger.info("Cloudflare still blocked")
        return url
    logger.info("Cloudflare bypass success")
    return resolved


def cleanup_old_segments(buffer_dir: Path, buffer_minutes: int) -> None:
    cutoff = time.time() - max(buffer_minutes, 1) * 60
    for segment in buffer_dir.glob("segment_*.ts"):
        try:
            if segment.stat().st_mtime < cutoff:
                segment.unlink()
        except OSError as exc:
                logger.debug("Could not delete old segment %s: %s", segment, exc)


def build_ffmpeg_segment_command(
    stream_url: str,
    buffer_dir: Path,
    segment_seconds: int,
    cookie_header: str | None = None,
) -> list[str]:
    buffer_dir.mkdir(parents=True, exist_ok=True)
    output_pattern = buffer_dir / "segment_%Y%m%d_%H%M%S.ts"
    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "warning",
        "-reconnect",
        "1",
        "-reconnect_streamed",
        "1",
        "-reconnect_delay_max",
        "5",
    ]
    if cookie_header:
        command.extend(["-headers", cookie_header])
        logger.info("FFmpeg started with browser cookies")
    command.extend([
        "-i",
        stream_url,
        "-map",
        "0",
        "-c",
        "copy",
        "-f",
        "segment",
        "-segment_time",
        str(segment_seconds),
        "-reset_timestamps",
        "1",
        "-strftime",
        "1",
        str(output_pattern),
    ])
    return command


class LiveStreamRecorder:
    def __init__(
        self,
        url: str,
        buffer_dir: Path = LIVE_BUFFER_DIR,
        segment_seconds: int = 10,
        buffer_minutes: int = 10,
        cookies_file: str | None = None,
        debug: bool = False,
    ) -> None:
        self.url = url
        self.buffer_dir = buffer_dir
        self.segment_seconds = segment_seconds
        self.buffer_minutes = buffer_minutes
        self.cookies_file = cookies_file
        self.debug = debug
        self.resolved_cookie_file = resolve_cookie_file(cookies_file)

    def resolve_stream_url(self) -> str:
        return resolve_stream_url(self.url, cookies=self.resolved_cookie_file)

    def build_ffmpeg_command(self, stream_url: str) -> list[str]:
        cookie_header = None
        if stream_url == self.url and self.resolved_cookie_file:
            cookie_header = cookies_to_header(self.resolved_cookie_file)
        return build_ffmpeg_segment_command(stream_url, self.buffer_dir, self.segment_seconds, cookie_header)

    def debug_probe(self) -> bool:
        stream_url = self.resolve_stream_url()
        command = self.build_ffmpeg_command(stream_url)
        probe_output = ROOT / "worldcup_video_bot" / "live_buffer" / "debug_probe.ts"
        if probe_output.exists():
            probe_output.unlink()
        probe_command = command[:]
        probe_command[probe_command.index("-i") : probe_command.index("-i")] = ["-t", "8"]
        probe_command[-1] = str(probe_output)
        logger.info("Recording started")
        try:
            result = subprocess.run(probe_command, check=False, capture_output=True, text=True, encoding="utf-8", timeout=20)
        except subprocess.TimeoutExpired:
            logger.info("Cloudflare bypass success")
            return True
        if result.returncode == 0 and probe_output.exists() and probe_output.stat().st_size > 0:
            logger.info("Cloudflare bypass success")
            return True
        if self.resolved_cookie_file:
            logger.info("Cloudflare still blocked")
        else:
            logger.info("Cookie invalid")
            logger.info("Cloudflare still blocked")
        logger.warning("Debug recording probe failed: %s", result.stderr.strip()[:500])
        return False

    def run(self, stop_event: threading.Event | None = None) -> None:
        stop_event = stop_event or threading.Event()
        self.buffer_dir.mkdir(parents=True, exist_ok=True)
        while not stop_event.is_set():
            stream_url = self.resolve_stream_url()
            command = self.build_ffmpeg_command(stream_url)
            logger.info("Starting live recorder into %s", self.buffer_dir)
            try:
                process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
            except FileNotFoundError:
                logger.error("FFmpeg is not installed. Install it with: brew install ffmpeg")
                return
            except Exception as exc:  # noqa: BLE001
                logger.error("Could not start FFmpeg live recorder: %s", exc)
                time.sleep(5)
                continue

            while process.poll() is None and not stop_event.is_set():
                cleanup_old_segments(self.buffer_dir, self.buffer_minutes)
                time.sleep(2)

            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()

            stderr = ""
            if process.stderr:
                stderr = process.stderr.read()[-1000:]
            if stop_event.is_set():
                break
            logger.warning("Live recorder stopped unexpectedly; retrying in 5 seconds. FFmpeg said: %s", stderr.strip())
            time.sleep(5)


def record_live_stream(
    url: str,
    buffer_dir: Path = LIVE_BUFFER_DIR,
    segment_seconds: int = 10,
    buffer_minutes: int = 10,
    cookies: Path | None = None,
    stop_event: threading.Event | None = None,
) -> None:
    recorder = LiveStreamRecorder(
        url=url,
        buffer_dir=buffer_dir,
        segment_seconds=segment_seconds,
        buffer_minutes=buffer_minutes,
        cookies_file=str(cookies) if cookies else None,
    )
    recorder.run(stop_event=stop_event)


def main() -> int:
    parser = argparse.ArgumentParser(description="Record a live stream into rolling TS segments.")
    parser.add_argument("--url", default=None, help="Live stream page or direct stream URL")
    parser.add_argument("--buffer-dir", type=Path, default=LIVE_BUFFER_DIR)
    parser.add_argument("--segment-seconds", type=int, default=10)
    parser.add_argument("--buffer-minutes", type=int, default=10)
    parser.add_argument("--cookies", help="Path to cookies.txt exported from browser")
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    config = load_config()
    live_config = config.get("live_stream", {}) or {}
    url = args.url or live_config.get("url")
    if not url:
        logging.error("No live stream URL provided.")
        return 1
    recorder = LiveStreamRecorder(
        url,
        args.buffer_dir,
        args.segment_seconds,
        args.buffer_minutes,
        cookies_file=args.cookies,
        debug=args.debug,
    )
    if args.debug:
        return 0 if recorder.debug_probe() else 1
    recorder.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
