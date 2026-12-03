import hashlib
import json
import logging
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from ...core.config import settings
from ...core import repo
from ..media_probe import sha256_file

logger = logging.getLogger("ai-recap.scenes")


@dataclass
class SceneCut:
    index: int
    start: float
    end: float
    duration: float


def _tc_seconds(timecode: Any) -> float:
    value = getattr(timecode, "seconds", None)
    return float(value) if value is not None else float(timecode.get_seconds())


def _cache_key(media_sha: str, threshold: float, min_len_sec: float, frame_skip: int) -> str:
    raw = f"{media_sha}|{threshold:.3f}|{min_len_sec:.3f}|{frame_skip}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def detect_scene_cuts(
    media_path: str | Path,
    fps: float | None = None,
    *,
    duration: float | None = None,
    media_sha: str | None = None,
    threshold: float | None = None,
    min_len_sec: float | None = None,
    frame_skip: int | None = None,
) -> list[SceneCut]:
    media_path = Path(media_path)
    threshold = settings.scene_threshold if threshold is None else threshold
    min_len_sec = settings.scene_min_length_sec if min_len_sec is None else min_len_sec
    frame_skip = settings.scene_frame_skip if frame_skip is None else max(1, frame_skip)

    if media_sha is None:
        media_sha = sha256_file(media_path)

    cache_dir = settings.path("cache", "scenes")
    cache_file = cache_dir / f"{_cache_key(media_sha, threshold, min_len_sec, frame_skip)}.json"
    if cache_file.exists():
        try:
            payload = json.loads(cache_file.read_text(encoding="utf-8"))
            return [SceneCut(**item) for item in payload]
        except (json.JSONDecodeError, TypeError):
            logger.warning("Invalid scene cache %s, recomputing", cache_file)

    from scenedetect import SceneManager, open_video
    from scenedetect.detectors import ContentDetector

    video = open_video(str(media_path))
    manager = SceneManager()
    effective_fps = fps or getattr(video, "frame_rate", None) or 30.0
    min_len_frames = max(1, int(round(min_len_sec * effective_fps)))
    manager.add_detector(
        ContentDetector(threshold=threshold, min_scene_len=min_len_frames)
    )
    manager.detect_scenes(video, frame_skip=frame_skip, show_progress=False)
    scene_list = manager.get_scene_list(start_in_scene=True)

    if not scene_list:
        fallback_duration = duration or float(getattr(video, "duration", 0.0) or 0.0)
        cuts = [SceneCut(0, 0.0, fallback_duration, fallback_duration)]
    else:
        cuts = []
        for index, (start_tc, end_tc) in enumerate(scene_list):
            start = _tc_seconds(start_tc)
            end = _tc_seconds(end_tc)
            cuts.append(SceneCut(index, start, end, max(0.0, end - start)))

    cache_file.write_text(
        json.dumps([asdict(cut) for cut in cuts], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    logger.info("Detected %d scenes in %s", len(cuts), media_path.name)
    return cuts


def extract_thumbnail(
    media_path: str | Path,
    timestamp: float,
    out_path: Path,
    width: int = 320,
) -> bool:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        settings.ffmpeg_bin,
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        f"{max(0.0, timestamp):.3f}",
        "-i",
        str(media_path),
        "-frames:v",
        "1",
        "-vf",
        f"scale={width}:-2",
        "-q:v",
        "3",
        "-y",
        str(out_path),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        logger.warning("Thumbnail extraction failed for %s: %s", media_path.name, exc)
        return False
    if proc.returncode != 0 or not out_path.exists():
        logger.warning("ffmpeg thumbnail error: %s", proc.stderr.strip()[:200])
        return False
    return True


def process_media_scenes(
    project_id: str,
    media_id: str,
    threshold: float | None = None,
    min_len_sec: float | None = None,
    frame_skip: int | None = None,
) -> dict[str, Any]:
    media = repo.get_media(media_id)
    if media is None or media["project_id"] != project_id:
        raise ValueError("Media not found for this project")

    media_path = Path(media["path"])
    if not media_path.exists():
        raise FileNotFoundError(f"Source media is missing: {media_path}")

    repo.set_project_status(project_id, "detecting_scenes")
    try:
        cuts = detect_scene_cuts(
            media_path,
            media.get("fps"),
            duration=media.get("duration"),
            media_sha=media["sha256"],
            threshold=threshold,
            min_len_sec=min_len_sec,
            frame_skip=frame_skip,
        )

        thumb_dir = settings.path("cache", "thumbnails", media["sha256"])
        rows: list[dict[str, Any]] = []
        for cut in cuts:
            stamp = cut.start + min(0.5, max(0.0, cut.duration * 0.33))
            thumb_path = thumb_dir / f"{cut.index:04d}.jpg"
            ok = extract_thumbnail(media_path, stamp, thumb_path)
            rows.append(
                {
                    "index": cut.index,
                    "start": round(cut.start, 3),
                    "end": round(cut.end, 3),
                    "duration": round(cut.duration, 3),
                    "thumbnail_path": str(thumb_path) if ok else None,
                    "frame_paths": [str(thumb_path)] if ok else [],
                }
            )

        repo.replace_scenes(project_id, media_id, rows)
    except Exception:
        repo.set_project_status(project_id, "error")
        raise

    repo.set_project_status(project_id, "scenes_ready")
    return {"media_id": media_id, "scenes": len(rows)}
