from __future__ import annotations

import argparse
import json
import logging
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

try:
    import pytesseract
except ImportError:  # pragma: no cover - handled at runtime
    pytesseract = None


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "worldcup_video_bot" / "config.yaml"
SCORE_RE = re.compile(r"\b(\d{1,2})\s*[-:]\s*(\d{1,2})\b")


def load_config(path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    import yaml

    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def video_duration(path: Path) -> float:
    command = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(path),
    ]
    result = subprocess.run(command, check=False, capture_output=True, text=True, encoding="utf-8")
    try:
        return float(result.stdout.strip())
    except ValueError:
        return 0.0


def normalize_score(text: str) -> tuple[int, int] | None:
    cleaned = text.replace("O", "0").replace("o", "0").replace("|", "1")
    match = SCORE_RE.search(cleaned)
    if not match:
        return None
    return int(match.group(1)), int(match.group(2))


def crop_score_regions(frame: Any) -> list[Any]:
    height, width = frame.shape[:2]
    return [
        frame[0 : int(height * 0.22), 0:width],
        frame[0 : int(height * 0.28), 0 : int(width * 0.38)],
        frame[0 : int(height * 0.28), int(width * 0.62) : width],
        frame[0 : int(height * 0.18), int(width * 0.25) : int(width * 0.75)],
    ]


def ocr_score_changes(video_path: Path, interval_seconds: int = 2) -> list[dict[str, Any]]:
    if pytesseract is None:
        logging.warning("pytesseract is not installed; skipping OCR score detection.")
        return []
    try:
        import cv2
    except ImportError:
        logging.warning("opencv-python is not installed; skipping OCR score detection.")
        return []

    capture = cv2.VideoCapture(str(video_path))
    fps = capture.get(cv2.CAP_PROP_FPS) or 25
    frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    step = max(int(fps * interval_seconds), 1)
    events: list[dict[str, Any]] = []
    last_score: tuple[int, int] | None = None

    for frame_number in range(0, frame_count, step):
        capture.set(cv2.CAP_PROP_POS_FRAMES, frame_number)
        ok, frame = capture.read()
        if not ok:
            continue
        timestamp = int(frame_number / fps)
        detected_score = None
        for region in crop_score_regions(frame):
            gray = cv2.cvtColor(region, cv2.COLOR_BGR2GRAY)
            gray = cv2.resize(gray, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
            _, threshold = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            text = pytesseract.image_to_string(
                threshold,
                config="--psm 6 -c tessedit_char_whitelist=0123456789-:",
            )
            detected_score = normalize_score(text)
            if detected_score:
                break
        if not detected_score:
            continue
        if last_score is None:
            last_score = detected_score
            continue
        if detected_score != last_score and sum(detected_score) > sum(last_score):
            events.append(
                {
                    "type": "goal_or_score_change",
                    "timestamp": timestamp,
                    "confidence": 0.82,
                    "reason": f"score changed from {last_score[0]}-{last_score[1]} to {detected_score[0]}-{detected_score[1]}",
                }
            )
            last_score = detected_score

    capture.release()
    return events


def scene_change_events(video_path: Path, limit: int = 8) -> list[dict[str, Any]]:
    try:
        from scenedetect import ContentDetector, SceneManager, open_video

        video = open_video(str(video_path))
        manager = SceneManager()
        manager.add_detector(ContentDetector(threshold=32.0))
        manager.detect_scenes(video)
        scenes = manager.get_scene_list()
    except Exception as exc:  # noqa: BLE001
        logging.warning("PySceneDetect failed for %s: %s", video_path, exc)
        return []

    events = []
    for start, _end in scenes[:limit]:
        seconds = int(start.get_seconds())
        if seconds > 5:
            events.append(
                {
                    "type": "scene_change_cluster",
                    "timestamp": seconds,
                    "confidence": 0.43,
                    "reason": "rapid scene change detected by PySceneDetect",
                }
            )
    return events


def audio_peak_events(video_path: Path, duration: float, limit: int = 5) -> list[dict[str, Any]]:
    if duration <= 0:
        return []
    with tempfile.TemporaryDirectory() as tmpdir:
        wav_path = Path(tmpdir) / "audio.wav"
        command = [
            "ffmpeg",
            "-y",
            "-i",
            str(video_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            str(wav_path),
        ]
        result = subprocess.run(command, check=False, capture_output=True, text=True, encoding="utf-8")
        if result.returncode != 0 or not wav_path.exists():
            logging.warning("Could not extract audio for peak detection: %s", result.stderr.strip())
            return []

        import wave

        with wave.open(str(wav_path), "rb") as wav:
            frames_per_second = wav.getframerate()
            sample_width = wav.getsampwidth()
            total_frames = wav.getnframes()
            window = max(frames_per_second * 2, 1)
            peaks: list[tuple[float, int]] = []
            for frame_start in range(0, total_frames, window):
                data = wav.readframes(window)
                if not data:
                    break
                if sample_width != 2:
                    continue
                samples = [
                    int.from_bytes(data[index : index + 2], "little", signed=True)
                    for index in range(0, len(data), 2)
                ]
                if not samples:
                    continue
                amplitude = sum(abs(sample) for sample in samples) / len(samples)
                peaks.append((amplitude, int(frame_start / frames_per_second)))

    if not peaks:
        return []
    average = sum(item[0] for item in peaks) / len(peaks)
    selected = sorted((item for item in peaks if item[0] > average * 1.8), reverse=True)[:limit]
    return [
        {
            "type": "audio_peak",
            "timestamp": timestamp,
            "confidence": 0.38,
            "reason": "commentary or crowd volume peak detected",
        }
        for _amplitude, timestamp in selected
        if 5 < timestamp < duration - 5
    ]


def dedupe_events(events: list[dict[str, Any]], min_gap_seconds: int = 20) -> list[dict[str, Any]]:
    ordered = sorted(events, key=lambda item: (int(item.get("timestamp", 0)), -float(item.get("confidence", 0))))
    result: list[dict[str, Any]] = []
    for event in ordered:
        timestamp = int(event.get("timestamp", 0))
        if any(abs(timestamp - int(existing.get("timestamp", 0))) < min_gap_seconds for existing in result):
            continue
        result.append(event)
    return result


def detect_highlights(video_path: Path, output_path: Path | None = None) -> list[dict[str, Any]]:
    duration = video_duration(video_path)
    events = ocr_score_changes(video_path)
    if not events:
        logging.info("No OCR score changes found; using scene and audio fallback rules.")
        events = scene_change_events(video_path) + audio_peak_events(video_path, duration)
    events = dedupe_events(events)

    output_path = output_path or video_path.with_suffix(".highlight_events.json")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(events, indent=2, ensure_ascii=False), encoding="utf-8")
    logging.info("Wrote %s highlight events to %s", len(events), output_path)
    return events


def main() -> int:
    parser = argparse.ArgumentParser(description="Detect goal or highlight moments in a local video.")
    parser.add_argument("video", type=Path)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    detect_highlights(args.video, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
