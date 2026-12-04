from ...core.config import settings
from . import qwen_service


def synthesize(text: str, *, voice: str | None = None, speed: float | None = None) -> dict:
    selected = voice or settings.tts_voice
    if not selected.startswith('qwen:'):
        raise ValueError('Selecciona un perfil de voz Qwen3-TTS en Guion y voz.')
    return qwen_service.synthesize(text, voice=selected, speed=speed if speed is not None else settings.tts_speed)
