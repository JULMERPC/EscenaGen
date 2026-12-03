import importlib.util
import logging

from ...core.config import settings

logger = logging.getLogger("ai-recap.tts")


def kokoro_ready() -> bool:
    return (
        importlib.util.find_spec("kokoro") is not None
        and importlib.util.find_spec("torch") is not None
    )


def synthesize(text: str, *, voice: str | None = None, speed: float | None = None) -> dict:
    speed = speed if speed is not None else settings.kokoro_speed
    engine = settings.tts_engine.lower()
    if (voice or "").startswith("qwen:") or engine == "qwen3":
        from . import qwen_service
        return qwen_service.synthesize(text, voice=voice if (voice or "").startswith("qwen:") else "qwen:mi_voz", speed=speed)
    if engine not in {"auto", "kokoro", "sapi"}:
        raise ValueError(f"Motor de voz desconocido: {engine}")

    if engine in {"auto", "kokoro"} and kokoro_ready():
        try:
            from . import kokoro_service

            return kokoro_service.synthesize(text, voice=voice, speed=speed)
        except Exception as exc:  # noqa: BLE001 - fall back to Windows SAPI
            if engine == "kokoro":
                raise
            logger.warning("Kokoro unavailable (%s); falling back to SAPI", exc)

    if engine == "kokoro":
        raise RuntimeError("Kokoro is not installed. Install torch and the kokoro package.")

    from . import sapi_service

    return sapi_service.synthesize(text, voice=voice, speed=speed)
