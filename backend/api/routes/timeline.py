import mimetypes
import subprocess
import uuid
from pathlib import Path

import numpy as np
from fastapi import APIRouter, File, Form, HTTPException, UploadFile, Query, Response
from fastapi.responses import FileResponse

from ...core import repo
from ...core.config import settings
from ...core.jobs import runner
from ...models.timeline import SaveTimeline, Timeline, DraftTimeline, LoadGeneration
from ...services import generation_montage as generations
from ...services import timeline_recovery as recovery
from ...services import timeline_service as service
from ...services.media_probe import probe_media

router = APIRouter(prefix='/api/projects/{project_id}/timeline', tags=['timeline'])


def require_project(project_id):
    if not repo.get_project(project_id):
        raise HTTPException(404, 'Project not found')


def require_asset(project_id, asset_id):
    require_project(project_id)
    try:
        return service.asset(project_id, asset_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get('')
def get(project_id: str):
    require_project(project_id)
    return {**service.get_timeline(project_id), 'assets': service.assets(project_id)}


@router.put('')
def save(project_id: str, payload: SaveTimeline):
    require_project(project_id)
    try:
        return service.save_timeline(project_id, payload.revision, payload.timeline)
    except service.RevisionConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get('/drafts')
def drafts(project_id: str):
    require_project(project_id)
    return recovery.drafts(project_id)


@router.get('/generations')
def list_generations(project_id: str):
    require_project(project_id)
    return generations.list_generations(project_id)


@router.post('/balance-voice')
def balance_voice(project_id: str,payload: Timeline):
    require_project(project_id)
    from ...services.audio_levels import balance_voice
    try:return balance_voice(project_id,payload)
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc


@router.post('/generations/{render_id}/load')
def load_generation(project_id: str,render_id: str,payload: LoadGeneration):
    require_project(project_id)
    try:
        return generations.prepare(project_id,render_id,payload.revision,payload.script_id,payload.script)
    except service.RevisionConflict as exc:raise HTTPException(409,str(exc)) from exc
    except LookupError as exc:raise HTTPException(404,str(exc)) from exc
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc


@router.put('/drafts/{client_id}')
def save_draft(project_id: str, client_id: str, payload: DraftTimeline):
    require_project(project_id)
    try:
        return recovery.save_draft(project_id,client_id,payload)
    except service.RevisionConflict as exc:
        raise HTTPException(409,str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc


@router.delete('/drafts/{client_id}',status_code=204)
def discard_draft(project_id: str, client_id: str, sequence: int = Query(ge=1)):
    require_project(project_id)
    try:
        recovery.discard_draft(project_id,client_id,sequence)
    except service.RevisionConflict as exc:
        raise HTTPException(409,str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
    return Response(status_code=204)


@router.get('/history')
def history(project_id: str):
    require_project(project_id)
    return recovery.history(project_id)


@router.get('/history/{revision}')
def history_version(project_id: str, revision: int):
    require_project(project_id)
    item=recovery.version(project_id,revision)
    if item is None:
        raise HTTPException(404,'No existe esa versión en este proyecto')
    return item


@router.post('/export', status_code=202)
def export(project_id: str, payload: SaveTimeline):
    require_project(project_id)
    try:
        if not payload.timeline.clips:
            raise ValueError('Añade al menos un plano')
        saved = service.save_timeline(project_id, payload.revision, payload.timeline)
    except service.RevisionConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    job_id = runner.submit('timeline_export', service.export_timeline, project_id, saved, project_id=project_id)
    return {**runner.get(job_id), 'revision': saved['revision']}


@router.post('/assets')
def upload_audio(project_id: str, file: UploadFile = File(...), role: str = Form('audio')):
    require_project(project_id)
    suffix = Path(file.filename or '').suffix.lower()
    if suffix not in {'.wav', '.mp3', '.m4a', '.ogg', '.flac'}:
        raise HTTPException(400, 'Selecciona un archivo de audio WAV, MP3, M4A, OGG o FLAC')
    dest = settings.path('projects', project_id, 'timeline-audio') / f'{uuid.uuid4().hex}{suffix}'
    try:
        size = 0
        with dest.open('wb') as handle:
            while chunk := file.file.read(1024*1024):
                size += len(chunk)
                if size > 150*1024*1024:
                    raise ValueError('El audio no puede superar 150 MB')
                handle.write(chunk)
        probe = service.audio_info(dest)
        return service.register_asset(project_id, dest, Path(file.filename).name, 'audio', probe['duration'])
    except Exception as exc:
        dest.unlink(missing_ok=True)
        raise HTTPException(400, str(exc)) from exc


@router.post('/from-render')
def from_render(project_id: str):
    require_project(project_id)
    if service.get_timeline(project_id)['revision']:
        raise HTTPException(409, 'Ya existe un montaje. No se reemplazará tu edición.')
    renders = repo.list_renders(project_id)
    if not renders:
        raise HTTPException(400, 'Este proyecto aún no tiene un video generado')
    path = Path(renders[0]['path'])
    item = service.register_asset(project_id, path, 'Video generado (subtítulos integrados)')
    timeline = Timeline.model_validate({'clips': [{'id': uuid.uuid4().hex, 'asset_id': item['id'], 'start': 0, 'end': item['duration'], 'framing': 'cover', 'source_volume': 1}]})
    service.save_timeline(project_id, 0, timeline)
    return get(project_id)


@router.post('/effects/{preset}')
def effect_preset(project_id: str, preset: str):
    require_project(project_id)
    sounds = {
        'beep': ('Pitido agudo', 'sine=frequency=1800:duration=0.65', 'volume=0.25,afade=t=in:d=0.015,afade=t=out:st=0.3:d=0.35'),
        'hit': ('Golpe grave', 'sine=frequency=65:duration=0.7', 'volume=0.7,afade=t=out:st=0:d=0.7'),
        'riser': ('Barrido de tensión', 'anoisesrc=color=pink:duration=1.5:seed=42', 'highpass=f=500,lowpass=f=6000,volume=0.3,afade=t=in:d=1.35,afade=t=out:st=1.35:d=0.15'),
    }
    if preset not in sounds:
        raise HTTPException(404, 'Efecto no disponible')
    name, source, filters = sounds[preset]
    dest = settings.path('projects', project_id, 'timeline-audio') / f'preset-{preset}.wav'
    if not dest.exists():
        try:
            subprocess.run([settings.ffmpeg_bin, '-v', 'error', '-y', '-f', 'lavfi', '-i', source,
                            '-af', filters, '-ar', '48000', '-ac', '1', str(dest)], check=True, capture_output=True, timeout=30)
        except subprocess.SubprocessError as exc:
            dest.unlink(missing_ok=True)
            raise HTTPException(422, 'No se pudo preparar el efecto') from exc
    return service.register_asset(project_id, dest, name, 'audio')


@router.get('/assets/{asset_id}/file')
def source_file(project_id: str, asset_id: str):
    item = require_asset(project_id, asset_id)
    return FileResponse(item['path'], media_type=mimetypes.guess_type(item['path'])[0] or 'application/octet-stream')


@router.get('/assets/{asset_id}/framing')
def framing(project_id: str, asset_id: str):
    item = require_asset(project_id, asset_id)
    if item['kind'] != 'video':
        raise HTTPException(400,'El recurso no es un video')
    from ...services.video_framing import content_rect
    return content_rect(item['path'])


@router.get('/assets/{asset_id}/thumbnail')
def thumbnail(project_id: str, asset_id: str, time: float = 0):
    item = require_asset(project_id, asset_id)
    if item['kind'] != 'video':
        raise HTTPException(400, 'El recurso no es un video')
    time = round(max(0, min(time, max(0, item['duration']-.05))), 1)
    dest = settings.path('cache', 'timeline-thumbnails') / f'{asset_id}_{time}.jpg'
    if not dest.exists():
        try:
            subprocess.run([settings.ffmpeg_bin, '-v', 'error', '-y', '-ss', str(time), '-i', item['path'], '-frames:v', '1', '-vf', 'scale=240:-2', str(dest)], check=True, capture_output=True, timeout=30)
        except subprocess.SubprocessError as exc:
            raise HTTPException(422, 'No se pudo crear la miniatura') from exc
    return FileResponse(dest, media_type='image/jpeg')


@router.get('/assets/{asset_id}/waveform')
def waveform(project_id: str, asset_id: str):
    item = require_asset(project_id, asset_id)
    dest = settings.path('cache', 'timeline-waveforms') / f'{asset_id}.json'
    if dest.exists():
        return FileResponse(dest, media_type='application/json')
    import json
    try:
        proc = subprocess.run([settings.ffmpeg_bin, '-v', 'error', '-i', item['path'], '-t', '600', '-vn', '-ac', '1', '-ar', '24000', '-f', 'f32le', 'pipe:1'], check=True, capture_output=True, timeout=90)
        data = np.abs(np.frombuffer(proc.stdout, dtype=np.float32))
        peaks = [round(float(np.max(part)), 3) if part.size else 0 for part in np.array_split(data, 240)]
        result = {'peaks': peaks}
    except subprocess.SubprocessError:
        result = {'peaks': []}
    dest.write_text(json.dumps(result), encoding='utf8')
    return result
