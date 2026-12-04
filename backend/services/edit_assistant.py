"""Validated editing proposals from local Qwen or deterministic controls."""
import hashlib
import json
import uuid
import time
from pathlib import Path
from typing import Protocol

from ..core import repo
from ..core.db import db
from ..models.assistant import EditBrief, EditPlan
from ..models.timeline import Timeline, TimelineClip, Caption
from . import timeline_service as timeline_service

MODE_GUIDES = {
    'narrated': {'label': 'Tráiler narrado', 'structure': ['Gancho', 'Situación', 'Amenaza', 'Escalada', 'Cierre'],
                 'reference': 'Narración propia con escenas de apoyo; dejar respirar el sonido original.'},
    'original': {'label': 'Montaje con audio original', 'structure': ['Impacto inicial', 'Diálogo', 'Tensión', 'Acción', 'Título'],
                 'reference': 'Referencia 1: tráiler vertical, diálogo original, pausas y acentos de sonido.'},
    'curiosities': {'label': 'Curiosidades y preguntas', 'structure': ['Pregunta inicial', 'Hechos y contexto', 'Explicación', 'Hipótesis señalada', 'Respuesta y pregunta final'],
                    'reference': 'Referencia 2: narración explicativa y pregunta de qué habría pasado si. Los hechos requieren fuentes; las hipótesis deben identificarse.'},
}


def fingerprint(timeline):
    data = timeline.model_dump() if isinstance(timeline, Timeline) else timeline
    # Normalize default integers and explicit floats (0 vs 0.0) identically.
    data = Timeline.model_validate(Timeline.model_validate(data).model_dump()).model_dump()
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


class Planner(Protocol):
    name: str

    def plan(self, brief: EditBrief, timeline: Timeline, context: dict) -> dict: ...


class GuidedPlanner:
    name = 'guided'

    def plan(self, brief, timeline, context):
        operations, pending = [], ['La base guiada no interpreta el texto libre. Elige Qwen para preparar una propuesta a partir de instrucciones.']
        length = sum(c.end-c.start for c in timeline.clips)
        if timeline.clips and length > brief.target_duration+.04:
            operations.append({'type':'trim_sequence', 'duration':brief.target_duration})
            pending.append('El ajuste de duración recorta el final por tiempo; todavía no reconoce el final de una frase ni diseña cortes narrativos.')
        if not timeline.clips:
            pending.append('Añadir planos al montaje; esta base no selecciona escenas automáticamente.')
        elif length < brief.target_duration-.1:
            pending.append('El montaje actual es más corto que la duración solicitada; faltan planos y no se repetirán automáticamente.')
        if brief.mode == 'original' and timeline.clips:
            operations.append({'type':'use_original_audio'})
        elif not timeline.narration:
            pending.append('Preparar el guion y la narración; esta propuesta no genera una voz nueva.')
        if brief.mode == 'curiosities':
            pending.append('Comprobar hechos y fuentes antes de escribir la explicación; no presentar una hipótesis como un hecho.')
            if not brief.facts_and_sources.strip():
                pending.append('Faltan hechos y fuentes para responder a la pregunta.')
        if brief.preserve_dialogues and len(brief.protected_clip_ids) < brief.preserve_dialogues:
            pending.append(f'Seleccionar y comprobar {brief.preserve_dialogues} fragmentos de diálogo: no se han identificado automáticamente.')
        for clip_id in brief.protected_clip_ids:
            operations.append({'type':'clip_audio','clip_id':clip_id,'volume':1})
        if brief.protected_clip_ids and timeline.narration and brief.mode != 'original':
            pending.append('La narración sigue siendo continua. Revisar la superposición con los diálogos protegidos; las pausas automáticas y el ducking quedan pendientes.')
        if timeline.music and not timeline.music.muted:
            operations.append({'type':'track_volume', 'track':'music', 'volume':.15 if brief.style=='explanatory' else .22})
        pending.append('Elegir efectos y diseñar la progresión de tensión: requiere análisis del material o selección manual.')
        return {'title': MODE_GUIDES[brief.mode]['label']+' · propuesta guiada',
                'explanation':'Ajustes deterministas según los controles del formulario. En esta propuesta guiada se conserva la instrucción, sin interpretarla con un modelo.',
                'operations':operations,'pending':pending}


def execute_operations(project_id, before, plan, protected_ids=()):
    result = before.model_copy(deep=True)
    originals = {c.id:c for c in before.clips}

    def find(clip_id):
        for index, clip in enumerate(result.clips):
            if clip.id == clip_id:
                return index, clip
        raise ValueError(f'No existe el plano {clip_id} en este montaje')

    def check_cut(clip):
        source = timeline_service.asset(project_id,clip.asset_id)
        if source['kind'] != 'video' or clip.end > source['duration']+.04:
            raise ValueError('El recorte excede la duración del video de origen')

    for op in plan.operations:
        kind = op.type
        if kind == 'trim_clip':
            _, clip = find(op.clip_id)
            check_cut(TimelineClip.model_validate({**clip.model_dump(),'start':op.start,'end':op.end}))
            clip.start, clip.end = op.start, op.end
        elif kind == 'move_clip':
            index, clip = find(op.clip_id)
            result.clips.pop(index)
            result.clips.insert(min(op.position,len(result.clips)),clip)
        elif kind == 'remove_clip':
            index, _ = find(op.clip_id)
            result.clips.pop(index)
        elif kind == 'insert_clip':
            check_cut(op.clip)
            result.clips.insert(min(op.position,len(result.clips)),op.clip.model_copy(deep=True))
        elif kind == 'split_clip':
            index, clip = find(op.clip_id)
            if not clip.start+.1 <= op.source_time <= clip.end-.1:
                raise ValueError('La división debe estar dentro del plano, con al menos 0.1 s a cada lado')
            right = clip.model_copy(update={'id':uuid.uuid4().hex,'start':op.source_time})
            clip.end = op.source_time
            result.clips.insert(index+1,right)
        elif kind == 'clip_audio':
            _, clip = find(op.clip_id)
            clip.source_volume = op.volume
        elif kind == 'track_volume':
            track = getattr(result,op.track)
            if track is None:
                raise ValueError(f'No existe la pista {op.track}')
            track.volume = op.volume
        elif kind == 'add_effect':
            timeline_service.asset(project_id,op.effect.asset_id)
            result.effects.append(op.effect.model_copy(deep=True))
        elif kind == 'put_caption':
            result.captions = [c for c in result.captions if c.id != op.caption.id]+[op.caption.model_copy(deep=True)]
        elif kind == 'caption_style':
            result.caption_style = op.style.model_copy(deep=True)
        elif kind == 'trim_sequence':
            kept, cursor = [], 0.0
            for clip in result.clips:
                available = round(op.duration-cursor,6)
                if available < .1:
                    break
                clip.end = min(clip.end,clip.start+available)
                kept.append(clip)
                cursor += clip.end-clip.start
            result.clips = kept
            result.captions = [Caption.model_validate({**c.model_dump(),'end':min(c.end,cursor)})
                               for c in result.captions if c.start < cursor and min(c.end,cursor)>c.start]
            result.effects = [e for e in result.effects if e.offset < cursor]
        elif kind == 'use_original_audio':
            for clip in result.clips:
                timeline_service.audio_info(timeline_service.asset(project_id,clip.asset_id)['path'])
                clip.source_volume = 1
            if result.narration:
                result.narration = None
                result.captions = [] # Captions from the old voice do not describe the source dialogue.
    # Revalidate mutated Pydantic instances as fresh data, then enforce asset ownership.
    result = Timeline.model_validate(result.model_dump())
    timeline_service.validate(project_id,result)
    for clip_id in protected_ids:
        original = originals.get(clip_id)
        _, kept = find(clip_id)
        if original is None or (kept.asset_id,kept.start,kept.end) != (original.asset_id,original.start,original.end):
            raise ValueError('La propuesta recortaría un diálogo protegido. Aumenta la duración o cambia los planos protegidos.')
        if kept.source_volume <= 0:
            raise ValueError('Un diálogo protegido quedaría silenciado')
    return result


def build_context(project_id):
    assets = timeline_service.assets(project_id)
    by_path = {str(Path(a['path']).resolve()).casefold():a['id'] for a in assets}
    media_assets = {m['id']:by_path.get(str(Path(m['path']).resolve()).casefold()) for m in repo.list_media(project_id)}
    return {'project':repo.get_project(project_id),
            'assets':[{k:a[k] for k in ('id','name','kind','duration')} for a in assets],
            'scenes':[{**{k:s.get(k) for k in ('id','start_time','end_time','transcript')},
                       'asset_id':media_assets.get(s['media_id'])} for s in repo.list_scenes(project_id)]}


def _public(row):
    item = dict(row)
    for key in ('brief','plan','before_payload','after_payload','summary'):
        item[key] = json.loads(item[key])
    return item


def get_proposal(project_id, proposal_id):
    with db() as conn:
        row = conn.execute('SELECT * FROM edit_proposals WHERE project_id=? AND id=?',(project_id,proposal_id)).fetchone()
    if not row:
        raise ValueError('No existe esta propuesta en el proyecto')
    return _public(row)


def propose(project_id, request, planner=None, progress=None):
    started = time.monotonic()
    if timeline_service.get_timeline(project_id)['revision'] != request.revision:
        raise timeline_service.RevisionConflict('El montaje cambió. Recarga antes de preparar la propuesta.')
    timeline_service.validate(project_id,request.timeline)
    if planner is None and request.provider == 'qwen':
        from .qwen_edit_planner import QwenPlanner
        planner = QwenPlanner(project_id, request.visual_analysis, progress)
    planner = planner or GuidedPlanner()
    context = build_context(project_id)
    plan = EditPlan.model_validate(planner.plan(request.brief,request.timeline,context))
    candidate = execute_operations(project_id,request.timeline,plan,request.brief.protected_clip_ids)
    # A long model request must not create an apparently current proposal after a save.
    if timeline_service.get_timeline(project_id)['revision'] != request.revision:
        raise timeline_service.RevisionConflict('El montaje cambió mientras Qwen trabajaba. Prepara otra propuesta.')
    # A short, deterministic diff is shown alongside the planner explanation.
    summary = {'before_duration':round(sum(c.end-c.start for c in request.timeline.clips),3),
               'after_duration':round(sum(c.end-c.start for c in candidate.clips),3),
               'before_clips':len(request.timeline.clips),'after_clips':len(candidate.clips),
               'before_captions':len(request.timeline.captions),'after_captions':len(candidate.captions),
               'operations':len(plan.operations),'changed':fingerprint(request.timeline)!=fingerprint(candidate)}
    summary.update(seconds=round(time.monotonic()-started,1), visual_frames=getattr(planner,'visual_frames',0))
    proposal_id = uuid.uuid4().hex
    with db() as conn:
        conn.execute('INSERT INTO edit_proposals(id,project_id,base_revision,status,provider,brief,plan,before_payload,after_payload,summary,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                     (proposal_id,project_id,request.revision,'proposed',planner.name,request.brief.model_dump_json(),plan.model_dump_json(),
                      request.timeline.model_dump_json(),candidate.model_dump_json(),json.dumps(summary),repo.now()))
    return get_proposal(project_id,proposal_id)


def commit_proposal(project_id, proposal_id, request, undo=False):
    proposal = get_proposal(project_id,proposal_id)
    expected = proposal['after_payload'] if undo else proposal['before_payload']
    target = Timeline.model_validate(proposal['before_payload'] if undo else proposal['after_payload'])
    expected_status = 'applied' if undo else 'proposed'
    expected_revision = proposal['applied_revision'] if undo else proposal['base_revision']
    if fingerprint(request.timeline) != fingerprint(expected) or request.revision != expected_revision:
        raise timeline_service.RevisionConflict('El montaje cambió desde esta propuesta. Prepara otra o deshaz tus cambios locales primero.')
    timeline_service.validate(project_id,target)
    with db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute('SELECT revision FROM timelines WHERE project_id=?',(project_id,)).fetchone()
        revision = row['revision'] if row else 0
        status = conn.execute('SELECT status FROM edit_proposals WHERE id=?',(proposal_id,)).fetchone()['status']
        if revision != expected_revision or status != expected_status:
            raise timeline_service.RevisionConflict('La propuesta ya fue utilizada o el montaje cambió en otra ventana.')
        conn.execute('INSERT INTO timelines(project_id,revision,payload) VALUES(?,?,?) ON CONFLICT(project_id) DO UPDATE SET revision=excluded.revision,payload=excluded.payload',
                     (project_id,revision+1,target.model_dump_json()))
        conn.execute('UPDATE edit_proposals SET status=?,applied_revision=? WHERE id=?',
                     ('undone' if undo else 'applied',revision+1,proposal_id))
    return {'revision':revision+1,'timeline':target.model_dump(),'proposal':get_proposal(project_id,proposal_id)}
