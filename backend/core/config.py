from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_host: str = "127.0.0.1"
    app_port: int = 8100
    data_dir: str = ""

    ffmpeg_bin: str = "ffmpeg"
    ffprobe_bin: str = "ffprobe"

    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5:3b-instruct-q4_K_M"
    curiosity_model: str = "qwen3.5:4b-q4_K_M"
    assistant_model: str = "qwen3.5:4b-q4_K_M"
    assistant_timeout: int = 600

    whisper_model: str = "small"
    whisper_device: str = "auto"
    whisper_compute_type: str = "int8"

    clip_model: str = "ViT-B-32"
    clip_pretrained: str = "laion2b_s34b_b79k"

    tts_voice: str = "qwen:mi_voz"
    tts_speed: float = 1.0
    qwen_tts_url: str = "http://127.0.0.1:7861"
    qwen_tts_timeout: int = 1800

    scene_threshold: float = 27.0
    scene_min_length_sec: float = 0.6
    scene_frame_skip: int = 1

    render_codec: str = "h264_nvenc"
    render_fallback_codec: str = "libx264"
    render_fps: int = 30
    render_width: int = 1080
    render_height: int = 1920

    max_workers: int = 1

    @property
    def root(self) -> Path:
        return Path(self.data_dir).resolve() if self.data_dir else PROJECT_ROOT

    def path(self, *parts: str) -> Path:
        target = self.root.joinpath(*parts)
        target.mkdir(parents=True, exist_ok=True)
        return target

    @property
    def db_path(self) -> Path:
        return self.path("cache") / "app.db"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
