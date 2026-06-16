from __future__ import annotations

import argparse
import json
import logging
import subprocess
from pathlib import Path
from typing import Any

try:
    from highlight_detector import video_duration
except ImportError:  # pragma: no cover
    from .highlight_detector import video_duration


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "worldcup_video_bot" / "config.yaml"


def load_config(path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    import yaml

    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def safe_stem(path: Path) -> str:
    return "".join(char if char.isalnum() or char in {"-", "_"} else "_" for char in path.stem)[:80]


def load_events(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        logging.warning("Highlight events file is invalid JSON: %s", path)
        return []
    return data if isinstance(data, list) else []


def fallback_events(duration: float) -> list[dict[str, Any]]:
    if duration <= 0:
        return []
    return [
        {
            "type": "fallback_candidate",
            "timestamp": int(duration * ratio),
            "confidence": 0.25,
            "reason": f"default candidate near {int(ratio * 100)}% of the video",
        }
        for ratio in (0.25, 0.5, 0.75)
    ]


def cut_clip(input_path: Path, output_path: Path, start: float, length: float) -> bool:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        "ffmpeg",
        "-y",
        "-ss",
        f"{start:.2f}",
        "-i",
        str(input_path),
        "-t",
        f"{length:.2f}",
        "-c:v",
        "libx264",
        "-c:a",
        "aac",
        "-movflags",
        "+faststart",
        str(output_path),
    ]
    result = subprocess.run(command, check=False, capture_output=True, text=True, encoding="utf-8")
    if result.returncode != 0:
        logging.error("FFmpeg clip failed for %s: %s", output_path, result.stderr.strip())
        return False
    return True


def merge_clips(clips: list[Path], output_path: Path, max_seconds: int) -> Path | None:
    if not clips:
        return None
    output_path.parent.mkdir(parents=True, exist_ok=True)
    list_path = output_path.parent / f"{output_path.stem}_concat.txt"
    list_path.write_text(
        "\n".join(f"file '{clip.resolve().as_posix()}'" for clip in clips),
        encoding="utf-8",
    )
    command = [
        "ffmpeg",
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(list_path),
        "-t",
        str(max_seconds),
        "-c:v",
        "libx264",
        "-c:a",
        "aac",
        "-movflags",
        "+faststart",
        str(output_path),
    ]
    result = subprocess.run(command, check=False, capture_output=True, text=True, encoding="utf-8")
    if result.returncode != 0:
        logging.error("FFmpeg merge failed: %s", result.stderr.strip())
        return None
    return output_path


def make_clips(
    video_path: Path,
    events_path: Path,
    config: dict[str, Any] | None = None,
) -> tuple[list[Path], Path | None]:
    config = config or load_config()
    clips_dir = ROOT / str(config.get("clips_dir", "worldcup_video_bot/outputs/clips"))
    highlights_dir = ROOT / str(config.get("highlights_dir", "worldcup_video_bot/outputs/highlights"))
    duration = video_duration(video_path)
    events = load_events(events_path)
    if not events:
        logging.info("No highlight events found; generating default candidate clips.")
        events = fallback_events(duration)

    before = int(config.get("clip_before_goal_seconds", 25) or 25)
    after = int(config.get("clip_after_goal_seconds", 20) or 20)
    max_seconds = int(config.get("final_video_max_seconds", 180) or 180)
    clips: list[Path] = []
    base = safe_stem(video_path)

    for index, event in enumerate(events, start=1):
        timestamp = float(event.get("timestamp", 0) or 0)
        start = max(timestamp - before, 0)
        end = min(timestamp + after, duration) if duration > 0 else timestamp + after
        length = max(end - start, 5)
        output_path = clips_dir / f"{base}_clip_{index:02d}.mp4"
        if cut_clip(video_path, output_path, start, length):
            clips.append(output_path)

    final_path = highlights_dir / f"{base}_final_highlights.mp4"
    merged = merge_clips(clips, final_path, max_seconds)
    return clips, merged


def main() -> int:
    parser = argparse.ArgumentParser(description="Cut and merge highlight clips with FFmpeg.")
    parser.add_argument("video", type=Path)
    parser.add_argument("events", type=Path)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    clips, final = make_clips(args.video, args.events, load_config(args.config))
    print(json.dumps({"clips": [str(path) for path in clips], "final": str(final) if final else None}, ensure_ascii=False))
    return 0 if final else 1


if __name__ == "__main__":
    raise SystemExit(main())
