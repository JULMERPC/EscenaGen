import hashlib
import logging
from pathlib import Path

import numpy as np

from ...core.config import settings
from ...core.gpu import heavy_task

logger = logging.getLogger("ai-recap.kokoro")

SAMPLE_RATE = 24000
_pipelines: dict[str, object] = {}


def _lang_code(voice: str) -> str:
    return voice[:1] if voice else "e"


def _patch_local_model() -> Path | None:
    """Prefer curl-downloaded model files over the flaky HF client."""
    model_dir = settings.path("models", "kokoro")
    if not (model_dir / "kokoro-v1_0.pth").exists() or not (model_dir / "config.json").exists():
        return None
    import kokoro.model as kmodel
    import kokoro.pipeline as kpipeline
    from huggingface_hub import hf_hub_download as real_download

    def local_download(repo_id=None, filename=None, **kwargs):
        if filename:
            candidate = model_dir / filename
            if candidate.exists():
                return str(candidate)
        return real_download(repo_id=repo_id, filename=filename, **kwargs)

    kmodel.hf_hub_download = local_download
    kpipeline.hf_hub_download = local_download
    return model_dir


def get_pipeline(voice: str):
    lang = _lang_code(voice)
    if lang not in _pipelines:
        from kokoro import KPipeline

        _patch_local_model()
        logger.info("Loading Kokoro pipeline lang=%s", lang)
        _pipelines[lang] = KPipeline(lang_code=lang, repo_id="hexgrad/Kokoro-82M")
    return _pipelines[lang]


def cache_key(text: str, voice: str, speed: float) -> str:
    raw = f"{text.strip()}|{voice}|{speed:.2f}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def synthesize(
    text: str,
    *,
    voice: str | None = None,
    speed: float = 1.0,
) -> dict[str, object]:
    voice = voice or settings.kokoro_voice
    text = text.strip()
    if not text:
        raise ValueError("Text is empty")

    key = cache_key(text, voice, speed)
    out_path = settings.path("cache", "tts") / f"{key}.wav"
    if out_path.exists():
        import soundfile as sf

        info = sf.info(str(out_path))
        return {"path": str(out_path), "duration": float(info.duration), "voice": voice, "cached": True}

    with heavy_task():
        pipeline = get_pipeline(voice)
        chunks: list[np.ndarray] = []
        for _, _, audio in pipeline(text, voice=voice, speed=speed):
            if hasattr(audio, "detach"):
                audio = audio.detach().cpu().numpy()
            chunks.append(np.asarray(audio, dtype=np.float32).reshape(-1))

    if not chunks:
        raise RuntimeError("Kokoro returned no audio")

    samples = np.concatenate(chunks).astype(np.float32)
    peak = float(np.max(np.abs(samples))) if samples.size else 0.0
    if peak > 0:
        samples = samples / peak * 0.95

    import soundfile as sf

    sf.write(str(out_path), samples, SAMPLE_RATE)
    duration = samples.size / SAMPLE_RATE
    return {"path": str(out_path), "duration": round(duration, 3), "voice": voice, "cached": False}
