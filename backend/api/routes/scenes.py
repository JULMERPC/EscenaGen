from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from ...core import repo
from ...core.jobs import runner
from ...models.schemas import DetectScenesRequest, JobOut, SceneOut
from ...services.scene_detection.detector import process_media_scenes

router = APIRouter(prefix="/api", tags=["scenes"])


@router.post(
    "/projects/{project_id}/media/{media_id}/scenes/detect",
    response_model=JobOut,
    status_code=202,
)
def detect_scenes(
    project_id: str,
    media_id: str,
    payload: DetectScenesRequest | None = None,
) -> dict:
    if repo.get_project(project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    media = repo.get_media(media_id)
    if media is None or media["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Media not found for this project")

    options = payload or DetectScenesRequest()
    job_id = runner.submit(
        "scene_detection",
        process_media_scenes,
        project_id,
        media_id,
        options.threshold,
        options.min_scene_length_sec,
        options.frame_skip,
        project_id=project_id,
    )
    return runner.get(job_id)


@router.get("/projects/{project_id}/scenes", response_model=list[SceneOut])
def list_scenes(project_id: str, media_id: str | None = None) -> list[dict]:
    if repo.get_project(project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return repo.list_scenes(project_id, media_id)


@router.get("/scenes/{scene_id}/thumbnail")
def scene_thumbnail(scene_id: str) -> FileResponse:
    scene = repo.get_scene(scene_id)
    if scene is None or not scene.get("thumbnail_path"):
        raise HTTPException(status_code=404, detail="Thumbnail not found")
    thumb = Path(scene["thumbnail_path"])
    if not thumb.exists():
        raise HTTPException(status_code=404, detail="Thumbnail file missing")
    return FileResponse(thumb, media_type="image/jpeg")


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: str) -> dict:
    job = runner.get(job_id) or repo.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job
