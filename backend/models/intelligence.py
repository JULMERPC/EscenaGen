from typing import Any, Literal

from pydantic import BaseModel, Field


class TranscribeRequest(BaseModel):
    language: str | None = None


class EmbeddingsRequest(BaseModel):
    pass


class SceneSearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=400)
    media_id: str | None = None
    top_k: int = Field(default=10, ge=1, le=50)


class SceneCandidate(BaseModel):
    scene_id: str
    media_id: str
    idx: int
    start_time: float
    end_time: float
    duration: float
    transcript: str = ""
    thumbnail_path: str | None = None
    score: float
    match_method: str = 'visual'
    visual_score: float | None = None
    text_score: float = 0
    needs_review: bool = False
    review_reason: str = ''
    frame_samples: int = 1
    description_score: float = 0


class ScriptGenerateRequest(BaseModel):
    model: str | None = None
    temperature: float = Field(default=0.35, ge=0.0, le=1.5)


class ScriptSegment(BaseModel):
    id: int
    narration: str
    visual_query_en: str = ""
    emotion: str = ""
    target_duration: float = 5.0
    keywords: list[str] = []
    scene_ids: list[int] = []
    source_refs: list[str] = []


class ScriptDraft(BaseModel):
    title: str
    hook: str
    segments: list[ScriptSegment]
    cta: str = ""
    hashtags: list[str] = []
    selections: dict[str, str] = Field(default_factory=dict)


class ScriptOut(BaseModel):
    id: str
    project_id: str
    model: str
    payload: dict[str, Any]
    created_at: str


class MatchRequest(BaseModel):
    top_k: int = Field(default=5, ge=1, le=20)
    spoiler_cutoff: float | None = Field(default=None, ge=0.0, le=1.0)


class SegmentMatch(BaseModel):
    segment_id: int
    narration: str
    candidates: list[SceneCandidate]


class TtsRequest(BaseModel):
    text: str = Field(min_length=1)
    voice: str | None = None
    speed: float = Field(default=1.0, ge=0.5, le=2.0)


class TtsOut(BaseModel):
    path: str
    duration: float
    voice: str
    cached: bool


class ManualSceneRequest(BaseModel):
    scene_id: str


class RenderClipIn(BaseModel):
    scene_id: str | None = None
    path: str | None = None
    start: float | None = None
    end: float | None = None
    mode: str = "cover"


class SubtitleLineIn(BaseModel):
    start: float
    end: float
    text: str


class RenderRequest(BaseModel):
    clips: list[RenderClipIn] = Field(min_length=1)
    narration_path: str | None = None
    music_path: str | None = None
    subtitle_lines: list[SubtitleLineIn] | None = None
    codec: str | None = None


class RenderOut(BaseModel):
    id: str | None = None
    path: str
    duration: float
    width: int
    height: int
    codec: str


class GenerateVideoRequest(BaseModel):
    model: str | None = None
    voice: str | None = None
    music: str | None = None
    spoiler_cutoff: float | None = Field(default=0.85, ge=0.0, le=1.0)
    script_id: str | None = None
    framing: Literal["cover", "blur"] = "cover"
    narration_path: str | None = None
