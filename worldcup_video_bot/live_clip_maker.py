from __future__ import annotations

import argparse
import logging
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "worldcup_video_bot" / "config.yaml"
LIVE_BUFFER_DIR = ROOT / "worldcup_video_bot" / "live_buffer"
HIGHLIGHTS_DIR = ROOT / "worldcup_video_bot" / "outputs" / "highlights"


def load_config(path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    import yaml

    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def parse_segment_time(path: Path) -> float | None:
    stem = path.stem
    prefix = "segment_"
    if not stem.startswith(prefix):
        return None
    try:
        dt = datetime.strptime(stem[len(prefix) :], "%Y%m%d_%H%M%S")
    except ValueError:
        return None
    return dt.timestamp()


def select_segments(buffer_dir: Path, start_time: float, end_time: float, segment_seconds: int) -> list[Path]:
    selected: list[Path] = []
    for segment in sorted(buffer_dir.glob("segment_*.ts")):
        segment_start = parse_segment_time(segment)
        if segment_start is None:
            segment_start = segment.stat().st_mtime
        segment_end = segment_start + segment_seconds
        if segment_end >= start_time and segment_start <= end_time:
            selected.append(segment)
    return selected


def make_live_goal_clip(
    event: dict[str, Any],
    buffer_dir: Path = LIVE_BUFFER_DIR,
    output_dir: Path = HIGHLIGHTS_DIR,
    before_seconds: int = 30,
    after_seconds: int = 30,
    segment_seconds: int = 10,
) -> Path | None:
    event_time = float(event.get("timestamp") or time.time())
    wait_seconds = max((event_time + after_seconds) - time.time(), 0)
    if wait_seconds:
        logging.info("Waiting %.1f seconds for post-goal buffer.", wait_seconds)
        time.sleep(wait_seconds)

    start_time = event_time - before_seconds
    end_time = event_time + after_seconds
    segments = select_segments(buffer_dir, start_time, end_time, segment_seconds)
    if not segments:
        logging.error("No live buffer segments found for score event window.")
        return None

    output_dir.mkdir(parents=True, exist_ok=True)
    event_stamp = datetime.fromtimestamp(event_time).strftime("%Y%m%d_%H%M%S")
    concat_list = output_dir / f"goal_{event_stamp}_segments.txt"
    temp_ts = output_dir / f"goal_{event_stamp}.ts"
    output_mp4 = output_dir / f"goal_{event_stamp}.mp4"

    concat_list.write_text("\n".join(f"file '{segment.resolve().as_posix()}'" for segment in segments), encoding="utf-8")
    concat_command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(concat_list),
        "-c",
        "copy",
        str(temp_ts),
    ]
    concat_result = subprocess.run(concat_command, check=False, capture_output=True, text=True, encoding="utf-8")
    if concat_result.returncode != 0:
        logging.error("Could not concatenate live segments: %s", concat_result.stderr.strip())
        return None

    first_start = parse_segment_time(segments[0]) or segments[0].stat().st_mtime
    offset = max(start_time - first_start, 0)
    duration = min(before_seconds + after_seconds, max(end_time - max(start_time, first_start), 1))
    mp4_command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-ss",
        f"{offset:.2f}",
        "-i",
        str(temp_ts),
        "-t",
        f"{duration:.2f}",
        "-c:v",
        "libx264",
        "-c:a",
        "aac",
        "-movflags",
        "+faststart",
        str(output_mp4),
    ]
    mp4_result = subprocess.run(mp4_command, check=False, capture_output=True, text=True, encoding="utf-8")
    if mp4_result.returncode != 0:
        logging.error("Could not create live goal mp4: %s", mp4_result.stderr.strip())
        return None
    logging.info("Created live goal clip: %s", output_mp4)
    return output_mp4


def main() -> int:
    parser = argparse.ArgumentParser(description="Create a goal clip from live TS buffer segments.")
    parser.add_argument("--timestamp", type=float, default=time.time(), help="Score event unix timestamp")
    parser.add_argument("--buffer-dir", type=Path, default=LIVE_BUFFER_DIR)
    parser.add_argument("--output-dir", type=Path, default=HIGHLIGHTS_DIR)
    parser.add_argument("--before", type=int, default=30)
    parser.add_argument("--after", type=int, default=30)
    parser.add_argument("--segment-seconds", type=int, default=10)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    clip = make_live_goal_clip(
        {"timestamp": args.timestamp},
        args.buffer_dir,
        args.output_dir,
        args.before,
        args.after,
        args.segment_seconds,
    )
    print(clip or "")
    return 0 if clip else 1


if __name__ == "__main__":
    raise SystemExit(main())
