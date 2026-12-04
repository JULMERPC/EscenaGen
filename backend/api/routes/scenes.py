from pathlib import Path
import hashlib
import subprocess
import threading
import uuid

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from ...core import repo
from ...core.config import settings
from ...core.jobs import runner
from ...models.schemas import DetectScenesRequest, JobOut, SceneOut
from ...services.scene_detection.detector import process_media_scenes

router = APIRouter(prefix="/api", tags=["scenes"])
_preview_lock = threading.Lock()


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


@router.get('/projects/{project_id}/scenes/{scene_id}/preview')
def scene_preview(project_id: str, scene_id: str):
    scene=repo.get_scene(scene_id)
    if scene is None or scene['project_id']!=project_id:
        raise HTTPException(404,'Escena no disponible en este proyecto')
    media=repo.get_media(scene['media_id'])
    source=Path(media['path'])
    if not source.is_file():
        raise HTTPException(404,'El archivo original no está disponible')
    stat=source.stat()
    key=hashlib.sha256(f"preview-v1|{scene_id}|{stat.st_size}|{stat.st_mtime_ns}|{scene['start_time']}|{scene['end_time']}".encode()).hexdigest()[:24]
    output=settings.path('cache','scene-previews')/f'{key}.mp4'
    with _preview_lock:
        if not output.exists():
            from ...services.video_framing import content_rect, crop_filter
            vf=crop_filter(content_rect(source))+'scale=640:640:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1'
            temporary=output.with_name(f'{key}-{uuid.uuid4().hex[:8]}.mp4')
            try:
                subprocess.run([settings.ffmpeg_bin,'-v','error','-y','-ss',str(scene['start_time']),'-i',str(source),
                                '-t',str(min(8,float(scene['duration']))),'-map','0:v:0','-map','0:a:0?',
                                '-vf',vf,'-r','24','-c:v','libx264','-preset','veryfast','-crf','25',
                                '-c:a','aac','-b:a','96k','-movflags','+faststart',str(temporary)],
                               check=True,capture_output=True,timeout=120)
                temporary.replace(output)
            except (subprocess.SubprocessError,OSError) as exc:
                temporary.unlink(missing_ok=True)
                raise HTTPException(422,'No se pudo preparar la vista previa de esta escena') from exc
    return FileResponse(output,media_type='video/mp4')
