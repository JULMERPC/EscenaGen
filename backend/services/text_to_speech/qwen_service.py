import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

import httpx
import soundfile as sf

from ...core.config import PROJECT_ROOT, settings
from ...core.gpu import heavy_task


def profile(voice: str) -> dict:
    profile_id = voice.removeprefix("qwen:")
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", profile_id):
        raise ValueError("Identificador de voz no válido")
    folder = settings.root / "assets" / "voices" / profile_id
    metadata = folder / "profile.json"
    if not metadata.exists():
        raise ValueError("El perfil de voz Qwen no está configurado")
    data = json.loads(metadata.read_text(encoding="utf-8"))
    reference = (folder / data["reference_audio"]).resolve()
    if not reference.is_relative_to(folder.resolve()) or not reference.is_file():
        raise ValueError("No se encuentra el audio de referencia del perfil")
    if not data.get("reference_text", "").strip():
        raise ValueError("El perfil necesita el texto de su grabación de referencia")
    return {**data, "id": profile_id, "reference_audio": str(reference)}


def voices() -> list[dict]:
    result = []
    for path in sorted((settings.root / "assets" / "voices").glob("*/profile.json")):
        try:
            data = profile(f"qwen:{path.parent.name}")
            result.append({"id": f"qwen:{data['id']}", "name": data.get("name", data["id"]), "engine": "qwen3"})
        except (ValueError, KeyError, OSError):
            continue
    return result


def available() -> bool:
    try:
        response = httpx.get(f"{settings.qwen_tts_url}/config", timeout=2)
        response.raise_for_status()
        return any(d.get("api_name") == "run_voice_clone" for d in response.json().get("dependencies", []))
    except (httpx.HTTPError, ValueError):
        return False


def ensure_service() -> None:
    if available():
        return
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
         str(PROJECT_ROOT / "scripts" / "start-qwen-tts.ps1")],
        cwd=PROJECT_ROOT, capture_output=True, timeout=30,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=True,
    )
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        if available():
            return
        time.sleep(1)
    raise RuntimeError("Qwen de voz sigue sin responder. Revisa logs/qwen-tts.err.log.")


def synthesize(text: str, *, voice: str, speed: float = 1.0) -> dict:
    if not text.strip():
        raise ValueError("Escribe el texto que quieres narrar")
    data = profile(voice)
    python = PROJECT_ROOT / ".venv-qwen-tts" / "Scripts" / "python.exe"
    if not python.exists():
        raise RuntimeError("Falta el entorno .venv-qwen-tts")
    reference_sha = hashlib.sha256(Path(data["reference_audio"]).read_bytes()).hexdigest()
    key = hashlib.sha256(json.dumps([text.strip(), reference_sha, data["reference_text"], speed, "qwen3-0.6b-base-v1"], ensure_ascii=False).encode()).hexdigest()[:24]
    out = settings.path("cache", "tts") / f"qwen_{key}.wav"
    cached = out.exists()
    if not cached:
        with heavy_task():
            if out.exists():
                info = sf.info(out)
                return {"path": str(out), "duration": info.duration, "voice": voice, "cached": True, "engine": "qwen3"}
            ensure_service()
            with tempfile.TemporaryDirectory(dir=settings.path("cache", "qwen-requests")) as tmp:
                folder = Path(tmp)
                request_file, result_file = folder / "request.json", folder / "result.json"
                raw = folder / "raw.wav"
                request_file.write_text(json.dumps({"url": settings.qwen_tts_url,
                    "reference_audio": data["reference_audio"], "reference_text": data["reference_text"],
                    "text": text.strip(), "output": str(raw),
                    "download_dir": str(settings.path("cache", "qwen-downloads"))}, ensure_ascii=False), encoding="utf-8")
                env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
                process = subprocess.run([str(python), str(PROJECT_ROOT / "scripts" / "qwen_tts_client.py"), str(request_file), str(result_file)],
                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=settings.qwen_tts_timeout,
                    env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                result = json.loads(result_file.read_text(encoding="utf-8")) if result_file.exists() else {}
                if process.returncode or result.get("error") or not raw.exists():
                    raise RuntimeError(f"No se pudo generar tu voz: {result.get('error') or process.stderr[-600:]}")
                waveform, sample_rate = sf.read(raw)
                if len(waveform) == 0:
                    raise RuntimeError("Qwen devolvió audio vacío")
                finished = folder / 'finished.wav'
                if speed == 1.0:
                    sf.write(finished, waveform, sample_rate)
                else:
                    subprocess.run([settings.ffmpeg_bin, "-v", "error", "-y", "-i", str(raw), "-af", f"atempo={speed}", str(finished)], check=True, capture_output=True, timeout=120)
                finished.replace(out)
    info = sf.info(out)
    return {"path": str(out), "duration": info.duration, "voice": voice, "cached": cached, "engine": "qwen3"}
