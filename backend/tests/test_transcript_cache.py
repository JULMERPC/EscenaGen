from contextlib import nullcontext
from types import SimpleNamespace
import uuid

import numpy as np

from backend.core.config import settings
from backend.services.transcription import whisper_service as service


def test_transcript_cache_separates_requested_language_and_model(tmp_path, monkeypatch):
    calls=[]
    monkeypatch.setattr(service,'heavy_task',nullcontext)
    monkeypatch.setattr(service,'_load_audio',lambda path:np.zeros(16000,dtype=np.float32))
    monkeypatch.setattr(service,'get_model',lambda:object())
    def collect(model,audio,language):
        calls.append((settings.whisper_model,language))
        return [],SimpleNamespace(language=language or 'en',language_probability=.9,duration=1)
    monkeypatch.setattr(service,'_collect',collect)
    monkeypatch.setattr(settings,'whisper_model','tiny')
    sha=uuid.uuid4().hex
    first=service.transcribe_media(tmp_path/'movie.mp4',sha,language='es')
    second=service.transcribe_media(tmp_path/'movie.mp4',sha)
    cached=service.transcribe_media(tmp_path/'movie.mp4',sha)
    assert first['language']=='es' and second['language']=='en'
    assert second==cached and len(calls)==2
    monkeypatch.setattr(settings,'whisper_model','base')
    service.transcribe_media(tmp_path/'movie.mp4',sha)
    assert len(calls)==3
