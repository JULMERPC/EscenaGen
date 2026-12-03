import time

from fastapi.testclient import TestClient

from backend.core import repo
from backend.core.db import db
from backend.core.jobs import JobRunner
from backend.main import app
from backend.services.subtitles.generator import narration_chunks, write_srt
from backend.models.intelligence import ScriptDraft
from backend.services.clip_matching import matcher


def test_job_result_survives_memory_loss():
    with TestClient(app):
        worker = JobRunner()
        try:
            job_id = worker.submit("verification", lambda: {"path": "result.mp4"})
            for _ in range(100):
                job = repo.get_job(job_id)
                if job["status"] == "done":
                    break
                time.sleep(0.02)
            assert job["status"] == "done"
            assert job["result"] == {"path": "result.mp4"}
            worker._jobs.clear()
            with TestClient(app) as client:
                assert client.get(f"/api/jobs/{job_id}").json()["result"] == job["result"]
        finally:
            worker._pool.shutdown(wait=True)


def test_interrupted_job_becomes_retryable_error():
    with TestClient(app) as client:
        project = client.post("/api/projects", json={"name": "Restart", "work_title": "Restart"}).json()
        with db() as conn:
            conn.execute(
                "INSERT INTO jobs (id,project_id,kind,status,created_at,updated_at) VALUES (?,?,?,?,?,?)",
                ("interrupted", project["id"], "generate_video", "running", "now", "now"),
            )
        worker = JobRunner()
        try:
            worker.recover_interrupted()
            assert repo.get_job("interrupted")["status"] == "error"
            assert repo.get_project(project["id"])["status"] == "error"
        finally:
            worker._pool.shutdown(wait=True)


def test_manual_script_can_be_created_and_selections_preserved():
    with TestClient(app) as client:
        project = client.post("/api/projects", json={"name": "Manual", "work_title": "Manual"}).json()
        url = f"/api/projects/{project['id']}/script"
        draft = {"title": "Manual", "hook": "Imagina...", "segments": [
            {"id": 1, "narration": "Todo cambió aquella noche."}], "selections": {"1": "explicit-scene"}}
        created = client.put(url, json=draft)
        assert created.status_code == 200
        assert created.json()["model"] == "manual"
        draft["segments"][0]["narration"] = "La ciudad desapareció."
        assert client.put(url, json=draft).json()["payload"]["selections"] == {"1": "explicit-scene"}
        draft["selections"] = {}
        assert client.put(url, json=draft).json()["payload"]["selections"] == {}


def test_long_narration_captions_keep_all_words_and_voice_duration(tmp_path):
    text = "Imagina que el lugar donde buscas ayuda se convierte en una trampa y nadie puede oírte."
    chunks = narration_chunks(text, 4.0, 8.0)
    assert " ".join(c["text"] for c in chunks) == text
    assert chunks[0]["start"] == 4.0
    assert abs(chunks[-1]["end"] - 12.0) < 0.001
    assert all(len(c["text"]) <= 34 for c in chunks)
    output = write_srt(chunks, tmp_path / "captions.srt").read_text(encoding="utf-8")
    assert "oírte." in output


def test_explicit_scene_survives_matching_without_loading_clip(monkeypatch):
    with TestClient(app) as client:
        project = client.post("/api/projects", json={"name": "Scenes", "work_title": "Scenes"}).json()
        pid = project["id"]
        media = repo.add_media(pid, "unused.mp4", "unused.mp4", "test-hash", {"duration": 20})
        repo.replace_scenes(pid, media["id"], [
            {"index": 0, "start": 0, "end": 5, "duration": 5},
            {"index": 1, "start": 5, "end": 10, "duration": 5},
        ])
        selected = repo.list_scenes(pid)[1]
        def unexpected_search(*args, **kwargs):
            raise AssertionError("Manual choices must not be replaced by visual search")
        monkeypatch.setattr(matcher, "_search_candidates", unexpected_search)
        draft = ScriptDraft(title="Test", hook="Test", segments=[{"id": 1, "narration": "Test"}],
                            selections={"1": selected["id"]})
        result = matcher.match_script(pid, draft)
        assert result[0].candidates[0].scene_id == selected["id"]
        assert draft.segments[0].scene_ids == [1]
