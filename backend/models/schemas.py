from typing import Literal

from pydantic import BaseModel, Field, field_validator
from ..core.config import settings

DurationTarget = Literal[30, 45, 60, 90]
Style = Literal["cinematic", "horror", "action", "mystery", "drama", "romance", "recommendation"]
SpoilerLevel = Literal["none", "light", "medium"]


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    work_title: str = Field(min_length=1, max_length=200)
    synopsis: str = ""
    duration_target: DurationTarget = 30
    style: Style = "cinematic"
    spoiler_level: SpoilerLevel = "none"
    voice: str = Field(default_factory=lambda:settings.tts_voice)
    video_mode: Literal['narrated','original','curiosities'] = 'narrated'
    facts_and_sources: str = Field(default='',max_length=6000)
    output_format: Literal['vertical','horizontal'] = 'vertical'

    @field_validator('voice')
    @classmethod
    def qwen_voice(cls,value):
        if not value.startswith('qwen:'):
            raise ValueError('Selecciona un perfil de voz Qwen3-TTS')
        return value


class ProjectOut(ProjectCreate):
    id: str
    status: str
    created_at: str
    updated_at: str


class ProjectObjective(BaseModel):
    video_mode: Literal['narrated','original','curiosities']
    facts_and_sources: str = Field(default='',max_length=6000)
    output_format: Literal['vertical','horizontal'] | None = None


class MediaOut(BaseModel):
    id: str
    project_id: str
    path: str
    filename: str
    sha256: str
    duration: float | None = None
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    video_codec: str | None = None
    audio_codec: str | None = None
    audio_streams: int = 0
    subtitle_streams: int = 0
    language: str | None = None
    created_at: str


class SceneOut(BaseModel):
    id: str
    project_id: str
    media_id: str
    idx: int
    start_time: float
    end_time: float
    duration: float
    thumbnail_path: str | None = None
    frame_paths: list[str] = []
    transcript: str = ""
    embedding_path: str | None = None
    created_at: str
    visual_description: str = ''
    description_query_en: str = ''
    description_reviewed: bool = False
    description_revision: int = 0


class DetectScenesRequest(BaseModel):
    threshold: float | None = None
    min_scene_length_sec: float | None = None
    frame_skip: int | None = None


class JobOut(BaseModel):
    id: str
    project_id: str | None = None
    kind: str
    status: str
    progress: float
    message: str
    result: object | None = None
    created_at: str
    updated_at: str
    cancel_requested: bool = False
