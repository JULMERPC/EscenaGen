import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

from ..core.config import settings

VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".avi", ".m4v", ".webm"}
SUBTITLE_EXTENSIONS = {".srt", ".ass", ".vtt"}


class MediaProbeError(RuntimeError):
    pass


def sha256_file(path: str | Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def _parse_rate(value: str | None) -> float | None:
    if not value or value in {"0/0", "N/A"}:
        return None
    if "/" in value:
        numerator, _, denominator = value.partition("/")
        try:
            den = float(denominator)
            return float(numerator) / den if den else None
        except ValueError:
            return None
    try:
        return float(value)
    except ValueError:
        return None


def probe_media(path: str | Path) -> dict[str, Any]:
    path = Path(path)
    if not path.exists():
        raise MediaProbeError(f"File not found: {path}")

    cmd = [
        settings.ffprobe_bin,
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except FileNotFoundError as exc:
        raise MediaProbeError("ffprobe not found. Install FFmpeg and add it to PATH.") from exc
    except subprocess.TimeoutExpired as exc:
        raise MediaProbeError(f"ffprobe timed out for {path.name}") from exc

    if proc.returncode != 0:
        raise MediaProbeError(f"ffprobe failed for {path.name}: {proc.stderr.strip()[:300]}")

    try:
        payload = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise MediaProbeError(f"ffprobe returned invalid JSON for {path.name}") from exc

    streams = payload.get("streams", [])
    fmt = payload.get("format", {})

    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = [s for s in streams if s.get("codec_type") == "audio"]
    subtitles = [s for s in streams if s.get("codec_type") == "subtitle"]

    if video is None:
        raise MediaProbeError(f"No video stream found in {path.name}")

    duration = None
    for candidate in (fmt.get("duration"), video.get("duration")):
        try:
            if candidate is not None:
                duration = float(candidate)
                break
        except (TypeError, ValueError):
            continue

    language = None
    for stream in (video, *(audio or [])):
        lang = (stream.get("tags") or {}).get("language")
        if lang:
            language = lang
            break
    if language is None:
        language = (fmt.get("tags") or {}).get("language")

    return {
        "duration": duration,
        "width": video.get("width"),
        "height": video.get("height"),
        "fps": _parse_rate(video.get("avg_frame_rate") or video.get("r_frame_rate")),
        "video_codec": video.get("codec_name"),
        "audio_codec": audio[0].get("codec_name") if audio else None,
        "audio_streams": len(audio),
        "subtitle_streams": len(subtitles),
        "language": language,
        "size_bytes": path.stat().st_size,
    }
