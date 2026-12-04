from pathlib import Path
import shutil
import uuid

from fastapi import APIRouter, HTTPException, File, Form, UploadFile
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from ...core import repo
from ...core.config import settings
from ...core.jobs import runner
from ...models.intelligence import (
    SceneCandidate,
    SceneSearchRequest,
    TranscribeRequest,
    TtsOut,
    TtsRequest,
)
from ...models.schemas import JobOut
from ...services.text_to_speech import tts_service
from ...services.transcription.whisper_service import run_transcription
from ...services.visual_analysis import clip_encoder
from ...services.text_to_speech import qwen_service

router = APIRouter(prefix="/api", tags=["intelligence"])


class VoiceSelection(BaseModel):
    voice: str


def _voices():
    return qwen_service.voices()


@router.get('/voices')
def list_voices():
    return {'voices': _voices(), 'qwen_online': qwen_service.available()}


@router.put('/projects/{project_id}/voice')
def select_voice(project_id: str, payload: VoiceSelection):
    _require_project(project_id)
    if payload.voice not in {v['id'] for v in _voices()}:
        raise HTTPException(status_code=400, detail='La voz seleccionada no está disponible')
    return repo.set_project_voice(project_id, payload.voice)


@router.post('/projects/{project_id}/narration')
async def import_narration(project_id: str, file: UploadFile | None = File(default=None), path: str | None = Form(default=None)):
    _require_project(project_id)
    def store():
        import soundfile as sf
        dest = settings.path('projects', project_id, 'narration') / f'{uuid.uuid4().hex}.wav'
        if file:
            with dest.open('wb') as handle:
                shutil.copyfileobj(file.file, handle)
        elif path and Path(path).is_file():
            shutil.copyfile(path, dest)
        else:
            raise ValueError('Selecciona un archivo WAV de narración')
        try:
            info = sf.info(dest)
            if info.duration <= 0:
                raise ValueError('La narración está vacía')
        except Exception:
            dest.unlink(missing_ok=True)
            raise ValueError('No se pudo leer el audio. Utiliza un archivo WAV válido.')
        return {'path': str(dest), 'duration': info.duration}
    try:
        return await run_in_threadpool(store)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _require_project(project_id: str) -> dict:
    project = repo.get_project(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


def _require_media(project_id: str, media_id: str) -> dict:
    media = repo.get_media(media_id)
    if media is None or media["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Media not found for this project")
    return media


@router.post(
    "/projects/{project_id}/media/{media_id}/transcribe",
    response_model=JobOut,
    status_code=202,
)
def transcribe(project_id: str, media_id: str, payload: TranscribeRequest | None = None) -> dict:
    _require_project(project_id)
    _require_media(project_id, media_id)
    language = payload.language if payload else None

    job_id = runner.submit(
        "transcription",
        run_transcription,
        project_id,
        media_id,
        language,
        project_id=project_id,
    )
    return runner.get(job_id)


@router.get("/projects/{project_id}/media/{media_id}/transcript")
def get_transcript(project_id: str, media_id: str) -> dict:
    _require_project(project_id)
    _require_media(project_id, media_id)
    transcript = repo.get_transcript(media_id)
    if transcript is None:
        raise HTTPException(status_code=404, detail="Transcript not found")
    return transcript


@router.post(
    "/projects/{project_id}/media/{media_id}/embeddings",
    response_model=JobOut,
    status_code=202,
)
def embed_scenes(project_id: str, media_id: str) -> dict:
    _require_project(project_id)
    _require_media(project_id, media_id)
    job_id = runner.submit(
        "scene_embeddings",
        clip_encoder.embed_project_scenes,
        project_id,
        media_id,
        project_id=project_id,
    )
    return runner.get(job_id)


@router.post("/projects/{project_id}/scenes/search", response_model=list[SceneCandidate])
def search_scenes(project_id: str, payload: SceneSearchRequest) -> list[dict]:
    _require_project(project_id)
    try:
        return clip_encoder.search_scenes(
            project_id, payload.query, media_id=payload.media_id, top_k=payload.top_k
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/projects/{project_id}/tts", response_model=TtsOut)
async def synthesize_tts(project_id: str, payload: TtsRequest) -> dict:
    project = _require_project(project_id)
    try:
        result = await run_in_threadpool(
            tts_service.synthesize,
            payload.text,
            voice=payload.voice or project['voice'] or settings.tts_voice,
            speed=payload.speed,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - report model/runtime errors
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return result


@router.get("/tts/{filename}")
def get_tts_file(filename: str) -> Path:
    path = settings.path("cache", "tts") / Path(filename).name
    if not path.exists():
        raise HTTPException(status_code=404, detail="Audio not found")
    from fastapi.responses import FileResponse

    return FileResponse(path, media_type="audio/wav")
