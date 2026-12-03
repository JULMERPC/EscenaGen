import json
import subprocess
import time

import pytest
from fastapi.testclient import TestClient

from backend.core.config import settings
from backend.main import app


@pytest.fixture(scope="module")
def source_clip(tmp_path_factory):
    out = tmp_path_factory.mktemp("render_api") / "src.mp4"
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
            "color=c=purple:s=320x240:d=2:r=30",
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


def test_render_job_produces_vertical_mp4(source_clip):
    with TestClient(app) as client:
        project_id = client.post(
            "/api/projects",
            json={"name": "Render", "work_title": "Render work"},
        ).json()["id"]

        started = client.post(
            f"/api/projects/{project_id}/render",
            json={
                "clips": [{"path": str(source_clip), "start": 0.0, "end": 1.0}],
                "codec": "libx264",
            },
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
        result = job["result"]
        assert result["width"] == 1080 and result["height"] == 1920

        renders = client.get(f"/api/projects/{project_id}/renders").json()
        assert renders and renders[0]["id"] == result["id"]

        file_response = client.get(f"/api/projects/{project_id}/renders/{result['id']}/file")
        assert file_response.status_code == 200
        assert file_response.headers["content-type"] == "video/mp4"

        probe = subprocess.run(
            [
                settings.ffprobe_bin,
                "-v",
                "error",
                "-show_entries",
                "stream=width,height",
                "-of",
                "json",
                result["path"],
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
        )
        stream = json.loads(probe.stdout)["streams"][0]
        assert stream["width"] == 1080 and stream["height"] == 1920
