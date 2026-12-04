from typing import Annotated, Literal

from pydantic import Field

from .timeline import StrictModel, Timeline, TimelineClip, SoundEffect, Caption, CaptionStyle


class EditBrief(StrictModel):
    mode: Literal['narrated', 'original', 'curiosities'] = 'narrated'
    instruction: str = Field(min_length=8, max_length=3000)
    target_duration: float = Field(default=45, ge=5, le=180)
    style: Literal['tension', 'dynamic', 'explanatory'] = 'tension'
    preserve_dialogues: int = Field(default=0, ge=0, le=5)
    protected_clip_ids: list[str] = Field(default_factory=list, max_length=20)
    facts_and_sources: str = Field(default='', max_length=6000)


class TrimCut(StrictModel):
    type: Literal['trim_clip']
    clip_id: str
    start: float = Field(ge=0)
    end: float = Field(gt=0)


class MoveCut(StrictModel):
    type: Literal['move_clip']
    clip_id: str
    position: int = Field(ge=0, le=299)


class RemoveCut(StrictModel):
    type: Literal['remove_clip']
    clip_id: str


class InsertCut(StrictModel):
    type: Literal['insert_clip']
    position: int = Field(ge=0, le=299)
    clip: TimelineClip


class SplitCut(StrictModel):
    type: Literal['split_clip']
    clip_id: str
    source_time: float = Field(gt=0)


class ClipAudio(StrictModel):
    type: Literal['clip_audio']
    clip_id: str
    volume: float = Field(ge=0, le=2)


class TrackVolume(StrictModel):
    type: Literal['track_volume']
    track: Literal['narration', 'music']
    volume: float = Field(ge=0, le=2)


class AddEffect(StrictModel):
    type: Literal['add_effect']
    effect: SoundEffect


class PutCaption(StrictModel):
    type: Literal['put_caption']
    caption: Caption


class SetCaptionStyle(StrictModel):
    type: Literal['caption_style']
    style: CaptionStyle


class TrimSequence(StrictModel):
    type: Literal['trim_sequence']
    duration: float = Field(ge=1, le=600)


class OriginalAudio(StrictModel):
    type: Literal['use_original_audio']


Operation = Annotated[TrimCut | MoveCut | RemoveCut | InsertCut | SplitCut | ClipAudio |
                      TrackVolume | AddEffect | PutCaption | SetCaptionStyle |
                      TrimSequence | OriginalAudio, Field(discriminator='type')]


class EditPlan(StrictModel):
    title: str = Field(min_length=1, max_length=150)
    explanation: str = Field(min_length=1, max_length=2000)
    operations: list[Operation] = Field(default_factory=list, max_length=100)
    pending: list[str] = Field(default_factory=list, max_length=20)


class ProposalRequest(StrictModel):
    revision: int = Field(ge=0)
    timeline: Timeline
    brief: EditBrief
    provider: Literal['guided', 'qwen'] = 'guided'
    visual_analysis: bool = False


class ProposalAction(StrictModel):
    revision: int = Field(ge=0)
    timeline: Timeline
