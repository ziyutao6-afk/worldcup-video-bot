from __future__ import annotations

import argparse
import logging
import re
import subprocess
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "worldcup_video_bot" / "config.yaml"
LIVE_BUFFER_DIR = ROOT / "worldcup_video_bot" / "live_buffer"
SCORE_RE = re.compile(r"\b(\d{1,2})\s*[-:]\s*(\d{1,2})\b")


def load_config(path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    import yaml

    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def normalize_score(text: str) -> str | None:
    cleaned = text.replace("O", "0").replace("o", "0").replace("|", "1")
    match = SCORE_RE.search(cleaned)
    if not match:
        return None
    return f"{int(match.group(1))}-{int(match.group(2))}"


def latest_segment(buffer_dir: Path) -> Path | None:
    segments = sorted(buffer_dir.glob("segment_*.ts"), key=lambda path: path.stat().st_mtime, reverse=True)
    return segments[0] if segments else None


def extract_frame(segment: Path, output_path: Path) -> bool:
    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-sseof",
        "-1",
        "-i",
        str(segment),
        "-frames:v",
        "1",
        "-y",
        str(output_path),
    ]
    result = subprocess.run(command, check=False, capture_output=True, text=True, encoding="utf-8")
    if result.returncode != 0:
        logging.debug("Screenshot extraction failed for %s: %s", segment, result.stderr.strip())
        return False
    return output_path.exists()


def read_score_from_image(image_path: Path, crop: dict[str, int]) -> tuple[str | None, float]:
    import cv2
    import pytesseract

    image = cv2.imread(str(image_path))
    if image is None:
        return None, 0.0
    height, width = image.shape[:2]
    x = max(int(crop.get("x", 0)), 0)
    y = max(int(crop.get("y", 0)), 0)
    w = max(int(crop.get("w", width)), 1)
    h = max(int(crop.get("h", height)), 1)
    cropped = image[y : min(y + h, height), x : min(x + w, width)]
    if cropped.size == 0:
        return None, 0.0
    gray = cv2.cvtColor(cropped, cv2.COLOR_BGR2GRAY)
    gray = cv2.resize(gray, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    _, threshold = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    data = pytesseract.image_to_data(
        threshold,
        config="--psm 6 -c tessedit_char_whitelist=0123456789-:",
        output_type=pytesseract.Output.DICT,
    )
    text = " ".join(data.get("text", []))
    score = normalize_score(text)
    confidences = []
    for value in data.get("conf", []):
        try:
            numeric = float(value)
        except (TypeError, ValueError):
            continue
        if numeric >= 0:
            confidences.append(numeric / 100)
    confidence = sum(confidences) / len(confidences) if confidences else (0.7 if score else 0.0)
    return score, confidence


def detect_score_events(
    buffer_dir: Path = LIVE_BUFFER_DIR,
    crop: dict[str, int] | None = None,
    interval_seconds: int = 2,
    min_confidence: float = 0.6,
) -> Iterator[dict[str, Any]]:
    crop = crop or {"x": 0, "y": 0, "w": 500, "h": 120}
    stable_score: str | None = None
    pending_score: str | None = None
    pending_count = 0

    with tempfile.TemporaryDirectory() as tmpdir:
        frame_path = Path(tmpdir) / "latest.jpg"
        while True:
            segment = latest_segment(buffer_dir)
            if not segment:
                logging.info("Waiting for live buffer segments in %s", buffer_dir)
                time.sleep(interval_seconds)
                continue
            if not extract_frame(segment, frame_path):
                time.sleep(interval_seconds)
                continue
            score, confidence = read_score_from_image(frame_path, crop)
            if not score or confidence < min_confidence:
                logging.debug("No confident score found. score=%s confidence=%.2f", score, confidence)
                time.sleep(interval_seconds)
                continue

            if score == pending_score:
                pending_count += 1
            else:
                pending_score = score
                pending_count = 1

            if pending_count >= 2 and stable_score is None:
                stable_score = score
                logging.info("Initial stable score detected: %s", stable_score)
            elif pending_count >= 2 and stable_score != score:
                old_score = stable_score
                stable_score = score
                event_time = time.time()
                event = {
                    "old_score": old_score,
                    "new_score": score,
                    "timestamp": event_time,
                    "detected_at": datetime.fromtimestamp(event_time).isoformat(timespec="seconds"),
                    "confidence": round(confidence, 2),
                }
                logging.info("Score change detected: %s -> %s", old_score, score)
                yield event

            time.sleep(interval_seconds)


def parse_crop(value: str) -> dict[str, int]:
    parts = [int(part.strip()) for part in value.split(",")]
    if len(parts) != 4:
        raise argparse.ArgumentTypeError("Crop must be x,y,w,h")
    return {"x": parts[0], "y": parts[1], "w": parts[2], "h": parts[3]}


def main() -> int:
    parser = argparse.ArgumentParser(description="Detect live score changes from the latest stream buffer screenshots.")
    parser.add_argument("--buffer-dir", type=Path, default=LIVE_BUFFER_DIR)
    parser.add_argument("--crop", type=parse_crop, default=None, help="Scoreboard crop as x,y,w,h")
    parser.add_argument("--interval", type=int, default=2)
    parser.add_argument("--min-confidence", type=float, default=0.6)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    for event in detect_score_events(args.buffer_dir, args.crop, args.interval, args.min_confidence):
        print(event)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
