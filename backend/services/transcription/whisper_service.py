import json
import hashlib
import logging
import subprocess
from pathlib import Path
from typing import Any

import numpy as np

from ...core import repo
from ...core.config import settings
from ...core.gpu import ctranslate_cuda_available, cuda_available, heavy_task
from ..media_probe import sha256_file

logger = logging.getLogger("ai-recap.whisper")

_model = None


def _resolve_device() -> tuple[str, str]:
    device = (settings.whisper_device or "auto").lower()
    if device == "auto":
        # CTranslate2 reports CUDA devices even without cuBLAS/cuDNN present,
        # so only opt into CUDA when PyTorch also confirms it.
        device = "cuda" if (ctranslate_cuda_available() and cuda_available()) else "cpu"
    compute = settings.whisper_compute_type or "int8"
    if device == "cpu":
        compute = "int8"
    return device, compute


def get_model():
    global _model
    if _model is None:
        from faster_whisper import WhisperModel

        device, compute = _resolve_device()
        logger.info("Loading faster-whisper %s on %s (%s)", settings.whisper_model, device, compute)
        try:
            _model = WhisperModel(
                settings.whisper_model,
                device=device,
                compute_type=compute,
                download_root=str(settings.path("models", "whisper")),
            )
        except Exception as exc:
            if device == "cpu":
                raise
            logger.warning("CUDA whisper failed (%s), falling back to CPU int8", exc)
            _model = WhisperModel(
                settings.whisper_model,
                device="cpu",
                compute_type="int8",
                download_root=str(settings.path("models", "whisper")),
            )
    return _model


class NoAudioError(RuntimeError):
    pass


def _load_audio(path: Path, sample_rate: int = 16000) -> np.ndarray:
    """Decode with FFmpeg to 16 kHz mono float32, avoiding PyAV version drift."""
    proc = subprocess.run(
        [
            settings.ffmpeg_bin,
            "-v",
            "error",
            "-i",
            str(path),
            "-vn",
            "-f",
            "f32le",
            "-ac",
            "1",
            "-ar",
            str(sample_rate),
            "pipe:1",
        ],
        capture_output=True,
        timeout=600,
    )
    if proc.returncode != 0:
        stderr = proc.stderr.decode("utf-8", "ignore")
        if "does not contain any stream" in stderr or "matches no streams" in stderr:
            raise NoAudioError(f"No audio stream in {path.name}")
        raise RuntimeError(stderr[-500:] or "audio decode failed")
    data = np.frombuffer(proc.stdout, dtype=np.float32).copy()
    if data.size == 0:
        raise NoAudioError(f"No audio samples in {path.name}")
    return data


def _collect(model, audio, language: str | None) -> tuple[list[dict[str, Any]], Any]:
    segments_iter, info = model.transcribe(
        audio,
        language=language,
        beam_size=5,
        vad_filter=True,
        word_timestamps=True,
    )
    segments: list[dict[str, Any]] = []
    for segment in segments_iter:
        words = []
        for word in segment.words or []:
            words.append(
                {
                    "start": round(float(word.start), 3),
                    "end": round(float(word.end), 3),
                    "word": word.word,
                    "probability": round(float(word.probability), 4),
                }
            )
        segments.append(
            {
                "start": round(float(segment.start), 3),
                "end": round(float(segment.end), 3),
                "text": segment.text.strip(),
                "words": words,
            }
        )
    return segments, info


def transcribe_media(media_path: str | Path, media_sha: str, language: str | None = None) -> dict[str, Any]:
    media_path = Path(media_path)
    parameters = json.dumps({"model": settings.whisper_model, "language": language, "decoder": 2}, sort_keys=True)
    cache_key = hashlib.sha256(parameters.encode()).hexdigest()[:16]
    cache_file = settings.path("cache", "transcripts") / f"{media_sha}_{cache_key}.json"
    if cache_file.exists():
        try:
            return json.loads(cache_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            logger.warning("Corrupt transcript cache %s, recomputing", cache_file)

    try:
        audio = _load_audio(media_path)
    except NoAudioError as exc:
        logger.warning("Skipping transcription: %s", exc)
        payload = {
            "language": None,
            "language_probability": 0.0,
            "duration": 0.0,
            "segments": [],
        }
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return payload

    with heavy_task():
        model = get_model()
        try:
            segments, info = _collect(model, audio, language)
        except RuntimeError as exc:
            if "cannot be loaded" not in str(exc) and "cublas" not in str(exc).lower():
                raise
            logger.warning("Whisper CUDA runtime failed (%s); retrying on CPU", exc)
            global _model
            _model = None
            settings.whisper_device = "cpu"
            model = get_model()
            segments, info = _collect(model, audio, language)

    payload = {
        "language": info.language,
        "language_probability": round(float(info.language_probability), 4),
        "duration": round(float(info.duration), 3),
        "segments": segments,
    }

    cache_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def associate_transcript_with_scenes(
    project_id: str,
    media_id: str,
    transcript: dict[str, Any],
) -> int:
    scenes = repo.list_scenes(project_id, media_id)
    segments = transcript.get("segments", [])
    for scene in scenes:
        overlapping = [
            segment["text"]
            for segment in segments
            if segment["end"] > scene["start_time"] and segment["start"] < scene["end_time"]
        ]
        repo.update_scene_transcript(scene["id"], " ".join(overlapping).strip())
    return len(scenes)


def run_transcription(project_id: str, media_id: str, language: str | None = None) -> dict[str, Any]:
    media = repo.get_media(media_id)
    if media is None or media["project_id"] != project_id:
        raise ValueError("Media not found for this project")

    media_path = Path(media["path"])
    if not media_path.exists():
        raise FileNotFoundError(f"Source media is missing: {media_path}")

    repo.set_project_status(project_id, "transcribing")
    try:
        digest = media.get("sha256") or sha256_file(media_path)
        transcript = transcribe_media(media_path, digest, language=language)
        repo.upsert_transcript(project_id, media_id, transcript)
        count = associate_transcript_with_scenes(project_id, media_id, transcript)
    except Exception:
        repo.set_project_status(project_id, "error")
        raise

    repo.set_project_status(project_id, "transcribed")
    return {
        "media_id": media_id,
        "language": transcript["language"],
        "segments": len(transcript["segments"]),
        "scenes_updated": count,
    }
