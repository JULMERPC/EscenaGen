import math
import struct
import subprocess
import wave

import pytest
from fastapi.testclient import TestClient

from backend.core import repo
from backend.core.config import settings
from backend.main import app
from backend.models.intelligence import ScriptDraft
from backend.services import pipeline


@pytest.fixture(scope="module")
def source_clip(tmp_path_factory):
    out = tmp_path_factory.mktemp("pipeline") / "movie.mp4"
    subprocess.run(
        [
            settings.ffmpeg_bin,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=navy:s=320x240:d=2:r=30",
            "-f",
            "lavfi",
            "-i",
            "color=c=orange:s=320x240:d=2:r=30",
            "-filter_complex",
            "[0:v][1:v]concat=n=2:v=1:a=0[out]",
            "-map",
            "[out]",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(out),
        ],
        check=True,
        timeout=120,
    )
    return out


def _fake_wav(path, seconds: float = 1.0) -> str:
    with wave.open(str(path), "w") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(24000)
        frames = bytearray()
        for index in range(int(24000 * seconds)):
            value = int(6000 * math.sin(2 * math.pi * 220 * index / 24000))
            frames += struct.pack("<h", value)
        handle.writeframes(bytes(frames))
    return str(path)


def test_generate_video_orchestration(source_clip, tmp_path, monkeypatch):
    with TestClient(app) as client:
        project_id = client.post(
            "/api/projects",
            json={"name": "Pipeline", "work_title": "Pipeline work", "duration_target": 30},
        ).json()["id"]
        media = client.post(
            f"/api/projects/{project_id}/media", data={"path": str(source_clip)}
        ).json()
        started = client.post(
            f"/api/projects/{project_id}/media/{media['id']}/scenes/detect", json={}
        )
        assert started.status_code == 202
        for _ in range(240):
            job = client.get(f"/api/jobs/{started.json()['id']}").json()
            if job["status"] in {"done", "error"}:
                break
            import time

            time.sleep(0.2)
        assert job["status"] == "done", job

    repo.upsert_transcript(
        project_id,
        media["id"],
        {
            "language": "es",
            "language_probability": 1.0,
            "duration": 4.0,
            "segments": [{"start": 0.0, "end": 4.0, "text": "una ciudad en ruinas", "words": []}],
        },
    )

    def fake_script(project_id, *, model=None, temperature=0.8):
        draft = ScriptDraft(
            title="T",
            hook="H",
            segments=[
                {
                    "id": 1,
                    "narration": "Todo comenzo en silencio.",
                    "visual_query_en": "a dark city",
                    "target_duration": 1.0,
                    "keywords": ["ciudad"],
                },
                {
                    "id": 2,
                    "narration": "Nada volvio a ser igual.",
                    "visual_query_en": "a ruined street",
                    "target_duration": 1.0,
                    "keywords": ["calle"],
                },
            ],
        )
        payload = draft.model_dump()
        payload["meta"] = {"planned_duration": 2.0}
        return repo.save_script(project_id, "fake", payload)

    scenes = repo.list_scenes(project_id)

    def fake_search(project_id, query, *, media_id=None, top_k=10):
        return [
            {
                "scene_id": scene["id"],
                "media_id": scene["media_id"],
                "idx": scene["idx"],
                "start_time": scene["start_time"],
                "end_time": scene["end_time"],
                "duration": scene["duration"],
                "transcript": scene.get("transcript", ""),
                "thumbnail_path": scene.get("thumbnail_path"),
                "score": 1.0 - scene["idx"] * 0.01,
            }
            for scene in scenes[:top_k]
        ]

    counter = {"n": 0}

    def fake_tts(text, *, voice=None, speed=None):
        counter["n"] += 1
        path = _fake_wav(tmp_path / f"tts_{counter['n']}.wav", 1.6)
        return {"path": path, "duration": 1.6, "voice": "qwen:mi_voz", "cached": False}

    monkeypatch.setattr(pipeline, "run_generate_script", fake_script)
    monkeypatch.setattr(pipeline.clip_encoder, "embed_project_scenes", lambda *a, **k: None)
    monkeypatch.setattr(pipeline.clip_encoder, "search_scenes", fake_search)
    monkeypatch.setattr(pipeline.tts_service, "synthesize", fake_tts)
    words='Todo comenzo en silencio Nada volvio a ser igual'.split()
    monkeypatch.setattr(pipeline,'transcribe_media',lambda *a,**k:{'segments':[{'words':[
        {'word':word,'start':i*1.6/len(words),'end':(i+1)*1.6/len(words)} for i,word in enumerate(words)]}]})

    result = pipeline.generate_video(project_id)

    assert result["width"] == 1080 and result["height"] == 1920
    assert counter['n']==1 and result['alignment']=='word_alignment'
    assert 1.2 <= result["duration"] <= 2.6
    assert repo.get_project(project_id)["status"] == "rendered"
    renders = repo.list_renders(project_id)
    assert renders and renders[0]["id"] == result["id"]

    # Starting from an imported file must also detect scenes automatically.
    with repo.db() as conn:
        conn.execute("DELETE FROM scenes WHERE media_id=?", (media["id"],))
    def dynamic_search(*args, **kwargs):
        nonlocal scenes
        scenes = repo.list_scenes(project_id)
        return fake_search(*args, **kwargs)
    monkeypatch.setattr(pipeline.clip_encoder, "search_scenes", dynamic_search)
    generated = pipeline.generate_video(project_id)
    assert repo.list_scenes(project_id)
    assert generated["duration"] == pytest.approx(1.6, abs=0.15)

    # Imported narration must retain its own timing and never synthesize a new voice.
    script=repo.get_latest_script(project_id)
    words='Todo comenzo en silencio Nada volvio a ser igual'.split()
    monkeypatch.setattr(pipeline,'transcribe_media',lambda *a,**k:{'segments':[{'words':[
        {'word':word,'start':i*1.6/len(words),'end':(i+1)*1.6/len(words)} for i,word in enumerate(words)]}]})
    def forbidden_tts(*args,**kwargs):raise AssertionError('Imported narration must not be regenerated')
    monkeypatch.setattr(pipeline.tts_service,'synthesize',forbidden_tts)
    narration=_fake_wav(tmp_path/'imported.wav',1.6)
    imported=pipeline.generate_video(project_id,script_id=script['id'],narration_path=narration)
    assert imported['narration_imported'] and imported['alignment']=='word_alignment'
    assert imported['duration']==pytest.approx(1.6,abs=.15)
    continuous_calls=[]
    def continuous_tts(text,**kwargs):
        continuous_calls.append(text)
        return {'path':narration,'duration':1.6,'voice':'qwen:me','cached':False}
    monkeypatch.setattr(pipeline.tts_service,'synthesize',continuous_tts)
    personal=pipeline.generate_video(project_id,script_id=script['id'],voice='qwen:me')
    assert len(continuous_calls)==1 and '\n\n' in continuous_calls[0]
    assert personal['voice']=='qwen:me' and not personal['narration_imported']
