import logging
from pathlib import Path
from typing import Any

import httpx

from ...core.config import settings

logger = logging.getLogger("ai-recap.ollama")


class OllamaError(RuntimeError):
    pass


def is_available(timeout: float = 3.0) -> bool:
    try:
        response = httpx.get(f"{settings.ollama_base_url}/api/tags", timeout=timeout)
        return response.status_code == 200
    except httpx.HTTPError:
        return False


def list_models() -> list[str]:
    try:
        response = httpx.get(f"{settings.ollama_base_url}/api/tags", timeout=10)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise OllamaError(f"Ollama is not reachable: {exc}") from exc
    return [model["name"] for model in response.json().get("models", [])]


def generate_json(
    prompt: str,
    *,
    model: str | None = None,
    system: str | None = None,
    temperature: float = 0.8,
    timeout: float = 600.0,
    schema: dict[str, Any] | None = None,
) -> str:
    model = model or settings.ollama_model
    payload: dict[str, Any] = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "format": schema or "json",
        "keep_alive": 0,
        "options": {"temperature": temperature, "num_predict": 4096, "num_ctx": 8192, "repeat_penalty": 1.1},
    }
    if system:
        payload["system"] = system
    if model.lower().startswith('qwen3'):
        payload['think']=False

    try:
        response = httpx.post(
            f"{settings.ollama_base_url}/api/generate",
            json=payload,
            timeout=timeout,
        )
    except httpx.HTTPError as exc:
        raise OllamaError(f"Ollama request failed: {exc}") from exc

    if response.status_code != 200:
        raise OllamaError(f"Ollama returned {response.status_code}: {response.text[:300]}")

    data = response.json()
    text = (data.get("response") or "").strip()
    if not text:
        raise OllamaError("Ollama returned an empty response")
    return text
