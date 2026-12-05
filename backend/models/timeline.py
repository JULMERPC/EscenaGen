from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)


class TimelineClip(StrictModel):
    id: str = Field(min_length=1, max_length=80)
    asset_id: str
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    framing: Literal['cover', 'blur'] = 'blur'
    source_volume: float = Field(default=0, ge=0, le=2)
    scale: float = Field(default=1, ge=.5, le=4)
    position_x: float = Field(default=0, ge=-100, le=100)
    position_y: float = Field(default=0, ge=-100, le=100)
    crop_top: float = Field(default=0, ge=0, le=45)
    crop_bottom: float = Field(default=0, ge=0, le=45)
    crop_left: float = Field(default=0, ge=0, le=45)
    crop_right: float = Field(default=0, ge=0, le=45)

    @model_validator(mode='after')
    def valid_range(self):
        if self.end - self.start < .1:
            raise ValueError('Cada plano debe durar al menos 0.1 segundos')
        return self


class AudioTrack(StrictModel):
    asset_id: str
    offset: float = Field(default=0, ge=0, le=600)
    source_start: float = Field(default=0, ge=0)
    volume: float = Field(default=1, ge=0, le=2)
    fade_in: float = Field(default=0, ge=0, le=10)
    fade_out: float = Field(default=.3, ge=0, le=10)
    muted: bool = False
    duration: float | None = Field(default=None, gt=0, le=600)


class SoundEffect(AudioTrack):
    id: str = Field(min_length=1, max_length=80)


class Caption(StrictModel):
    id: str = Field(min_length=1, max_length=80)
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    text: str = Field(min_length=1, max_length=250)

    @model_validator(mode='after')
    def valid_range(self):
        if self.end <= self.start:
            raise ValueError('El final del subtítulo debe ser posterior al inicio')
        return self


class CaptionStyle(StrictModel):
    enabled: bool = True
    font_size: int = Field(default=64, ge=32, le=110)
    margin_v: int = Field(default=340, ge=180, le=1100)
    highlight: bool = False


class Timeline(StrictModel):
    version: Literal[1] = 1
    output_format: Literal['vertical','horizontal'] = 'vertical'
    duck_music: bool = False
    duck_level: float = Field(default=.3,ge=0,le=1)
    clips: list[TimelineClip] = Field(default_factory=list, max_length=300)
    narration: AudioTrack | None = None
    music: AudioTrack | None = None
    effects: list[SoundEffect] = Field(default_factory=list, max_length=100)
    captions: list[Caption] = Field(default_factory=list, max_length=1500)
    caption_style: CaptionStyle = Field(default_factory=CaptionStyle)


class SaveTimeline(StrictModel):
    revision: int = Field(ge=0)
    timeline: Timeline


class DraftTimeline(SaveTimeline):
    sequence: int = Field(ge=1)


class LoadGeneration(StrictModel):
    revision: int = Field(ge=0)
    script_id: str | None = None
    script: dict | None = None
