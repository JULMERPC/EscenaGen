import logging
import os
import subprocess
from pathlib import Path

from ...core.config import settings

logger = logging.getLogger("ai-recap.sapi")

_voices: list[dict[str, str]] | None = None


def list_voices() -> list[dict[str, str]]:
    global _voices
    if _voices is not None:
        return _voices
    script = (
        "Add-Type -AssemblyName System.Speech;"
        "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        "$s.GetInstalledVoices() | ForEach-Object { "
        "$_.VoiceInfo.Name + '|' + $_.VoiceInfo.Culture.Name + '|' + $_.VoiceInfo.Gender };"
        "$s.Dispose()"
    )
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        timeout=60,
    )
    voices: list[dict[str, str]] = []
    for line in proc.stdout.splitlines():
        parts = line.strip().split("|")
        if len(parts) == 3:
            voices.append({"name": parts[0], "culture": parts[1], "gender": parts[2]})
    _voices = voices
    return voices


def pick_voice(preferred: str | None = None) -> str | None:
    voices = list_voices()
    if not voices:
        return None
    if preferred:
        for voice in voices:
            if preferred.lower() in voice["name"].lower():
                return voice["name"]
    for voice in voices:
        if voice["culture"].lower().startswith("es"):
            return voice["name"]
    return voices[0]["name"]


def synthesize(
    text: str,
    *,
    voice: str | None = None,
    speed: float = 1.0,
) -> dict[str, object]:
    text = text.strip()
    if not text:
        raise ValueError("Text is empty")
    if os.name != "nt":
        raise RuntimeError("SAPI is only available on Windows")

    chosen = pick_voice(voice)
    rate = max(-10, min(10, int(round((speed - 1.0) * 5))))
    key = f"sapi_{abs(hash((text, chosen, rate)))}"
    out_path = settings.path("cache", "tts") / f"{key}.wav"

    if not out_path.exists():
        script = (
            "Add-Type -AssemblyName System.Speech;"
            "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
            "$s.SetOutputToWaveFile($env:SAPI_OUT);"
            "if ($env:SAPI_VOICE) { $s.SelectVoice($env:SAPI_VOICE) };"
            "$s.Rate=[int]$env:SAPI_RATE;"
            "$s.Speak($env:SAPI_TEXT);"
            "$s.Dispose()"
        )
        env = dict(os.environ)
        env["SAPI_OUT"] = str(out_path)
        env["SAPI_VOICE"] = chosen or ""
        env["SAPI_RATE"] = str(rate)
        env["SAPI_TEXT"] = text
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            timeout=300,
            env=env,
        )
        if proc.returncode != 0 or not out_path.exists():
            raise RuntimeError(proc.stderr.strip()[-400:] or "SAPI synthesis failed")

    import soundfile as sf

    info = sf.info(str(out_path))
    return {
        "path": str(out_path),
        "duration": round(float(info.duration), 3),
        "voice": chosen or "default",
        "cached": True,
    }


def is_spanish_available() -> bool:
    return any(voice["culture"].lower().startswith("es") for voice in list_voices())
