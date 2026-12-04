import subprocess
import time

import pytest
from fastapi.testclient import TestClient

pytest.importorskip("scenedetect")

from backend.main import app


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    out = tmp_path_factory.mktemp("api") / "clip.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=red:s=320x240:d=1:r=30",
            "-f",
            "lavfi",
            "-i",
            "color=c=green:s=320x240:d=1:r=30",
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


def test_project_media_and_scenes_flow(clip):
    with TestClient(app) as client:
        health = client.get("/api/health").json()
        assert health["status"] == "ok"

        created = client.post(
            "/api/projects",
            json={
                "name": "Test project",
                "work_title": "Test work",
                "synopsis": "A test synopsis.",
                "duration_target": 30,
                "style": "cinematic",
                "spoiler_level": "none",
                "voice": "qwen:mi_voz",
            },
        )
        assert created.status_code == 201, created.text
        project_id = created.json()["id"]

        added = client.post(
            f"/api/projects/{project_id}/media",
            data={"path": str(clip)},
        )
        assert added.status_code == 201, added.text
        media = added.json()
        assert media["width"] == 320
        assert media["duration"] == pytest.approx(2.0, abs=0.3)

        started = client.post(
            f"/api/projects/{project_id}/media/{media['id']}/scenes/detect",
            json={},
        )
        assert started.status_code == 202, started.text
        job_id = started.json()["id"]

        job = {}
        for _ in range(240):
            job = client.get(f"/api/jobs/{job_id}").json()
            if job["status"] in {"done", "error"}:
                break
            time.sleep(0.25)

        assert job["status"] == "done", job
        assert job["result"]["scenes"] >= 2

        scenes = client.get(f"/api/projects/{project_id}/scenes").json()
        assert len(scenes) >= 2
        assert scenes[0]["start_time"] == pytest.approx(0.0, abs=0.3)

        thumb = client.get(f"/api/scenes/{scenes[0]['id']}/thumbnail")
        assert thumb.status_code == 200
        assert thumb.headers["content-type"] == "image/jpeg"
