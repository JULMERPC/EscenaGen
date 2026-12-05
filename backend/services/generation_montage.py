"""Immutable editable sources for a render; loading never saves the user's edit."""
import hashlib
import json
import subprocess
import uuid
from pathlib import Path

from ..core import repo
from ..core.config import settings
from ..core.db import db
from ..models.intelligence import ScriptDraft
from ..models.timeline import Timeline
from . import timeline_service as timeline


def fingerprint(payload):
    data=ScriptDraft.model_validate(payload).model_dump()
    for segment in data['segments']:
        segment.pop('scene_ids',None)  # Automatic matches are not a script edit.
    return hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def store(project_id,render_id,document,script_id=None,notes='',script_snapshot=None):
    timeline.validate(project_id,document)
    script=repo.get_script(script_id) if script_id else None
    if script_id and (not script or script['project_id']!=project_id):
        raise ValueError('El guion no pertenece al proyecto')
    payload=document.model_dump_json()
    signature=fingerprint(script_snapshot if script_snapshot is not None else script['payload']) if script else None
    with db() as conn:
        render=conn.execute('SELECT project_id FROM renders WHERE id=?',(render_id,)).fetchone()
        if not render or render['project_id']!=project_id:raise ValueError('La exportación no pertenece al proyecto')
        existing=conn.execute('SELECT payload,script_id,script_fingerprint FROM generated_montages WHERE render_id=?',(render_id,)).fetchone()
        if existing:
            if existing['payload']!=payload or existing['script_id']!=script_id or existing['script_fingerprint']!=signature:
                raise ValueError('La copia editable de esta exportación ya está guardada')
            return
        conn.execute('INSERT INTO generated_montages VALUES(?,?,?,?,?,?,?)',
                     (render_id,project_id,script_id,signature,payload,notes,repo.now()))


def list_generations(project_id):
    current=repo.get_latest_script(project_id)
    signature=fingerprint(current['payload']) if current else None
    with db() as conn:
        rows=conn.execute('SELECT * FROM generated_montages WHERE project_id=? ORDER BY created_at DESC,rowid DESC',(project_id,)).fetchall()
    return [dict(render_id=r['render_id'],script_id=r['script_id'],created_at=r['created_at'],notes=r['notes'],
                 matches_current_script=bool(current and r['script_id']==current['id'] and r['script_fingerprint']==signature),
                 output_format=json.loads(r['payload']).get('output_format','vertical'),clips=len(json.loads(r['payload'])['clips'])) for r in rows]


def prepare(project_id,render_id,revision,expected_script_id=None,expected_script=None):
    if timeline.get_timeline(project_id)['revision']!=revision:
        raise timeline.RevisionConflict('El montaje cambió en otra ventana. Recarga Montaje antes de llevar la generación.')
    with db() as conn:
        row=conn.execute('SELECT * FROM generated_montages WHERE project_id=? AND render_id=?',(project_id,render_id)).fetchone()
    if not row:raise LookupError('Esta exportación no conserva una copia editable. Genera un video nuevo para llevarlo a Montaje.')
    if expected_script_id is not None:
        current=repo.get_latest_script(project_id)
        if not expected_script or not current or expected_script_id!=row['script_id'] or current['id']!=expected_script_id or fingerprint(expected_script)!=row['script_fingerprint'] or fingerprint(current['payload'])!=row['script_fingerprint']:
            raise timeline.RevisionConflict('El guion o las escenas cambiaron después de generar este video. Genera el video de nuevo, o carga esa versión desde Exportaciones.')
    document=Timeline.model_validate_json(row['payload'])
    if expected_script_id is not None and document.output_format!=repo.get_project(project_id).get('output_format','vertical'):
        raise timeline.RevisionConflict('El formato cambió. Genera el video nuevo o carga la versión anterior desde Exportaciones.')
    timeline.validate(project_id,document)
    if timeline.get_timeline(project_id)['revision']!=revision:
        raise timeline.RevisionConflict('El montaje cambió durante la carga. Recarga antes de continuar.')
    return {'revision':revision,'timeline':document.model_dump(),'assets':timeline.assets(project_id),'notes':row['notes']}


def build(project_id,clips,narration_path,captions,music=None,output_format='vertical'):
    cuts=[];held=0
    for clip in clips:
        length=clip.duration if clip.duration is not None else clip.end-clip.start
        path=Path(clip.path);start=clip.start
        if length>clip.end-clip.start+.04:
            # Preserve a generated hold as a raw source, without voice or burned captions.
            path=settings.path('projects',project_id,'generation-sources')/f'hold_{uuid.uuid4().hex}.mp4'
            proc=subprocess.run([settings.ffmpeg_bin,'-v','error','-y','-ss',str(clip.start),'-t',str(clip.end-clip.start),'-i',clip.path,
                                 '-an','-vf',f'tpad=stop_mode=clone:stop_duration={length}','-t',str(length),
                                 '-c:v','libx264','-preset','veryfast','-pix_fmt','yuv420p',str(path)],capture_output=True,text=True,timeout=600)
            if proc.returncode:
                path.unlink(missing_ok=True)
                raise ValueError('No se pudo preparar un plano con el último fotograma prolongado')
            start=0;held+=1
        source=timeline.register_asset(project_id,path,Path(clip.path).name if not start==0 or path==Path(clip.path) else 'Plano con fotograma prolongado')
        cut={'id':uuid.uuid4().hex,'asset_id':source['id'],'start':start,'end':min(start+length,source['duration']),'framing':clip.mode}
        for field in ('scale','position_x','position_y','crop_top','crop_bottom','crop_left','crop_right'):cut[field]=getattr(clip,field)
        cuts.append(cut)
    length=sum(c['end']-c['start'] for c in cuts)
    payload={'output_format':output_format,'duck_music':bool(music),'clips':cuts,'captions':[dict(id=uuid.uuid4().hex,start=c['start'],end=min(c['end'],length),text=c['text']) for c in captions if c['start']<length]}
    if narration_path:
        voice=timeline.register_asset(project_id,narration_path,'Narración generada','audio')
        payload['narration']={'asset_id':voice['id'],'duration':length,'fade_out':0}
    if music:
        path=Path(music);path=path if path.is_absolute() else settings.root/path
        sound=timeline.register_asset(project_id,path,path.name,'audio')
        payload['music']={'asset_id':sound['id'],'volume':.22,'fade_in':.3,'fade_out':1}
    return Timeline.model_validate(payload),(f'{held} planos conservan su último fotograma prolongado como un recurso de video editable.' if held else '')


def capture(project_id,render_id,clips,narration_path,captions,music=None,script_id=None,script_snapshot=None,output_format='vertical'):
    document,notes=build(project_id,clips,narration_path,captions,music,output_format)
    store(project_id,render_id,document,script_id,notes,script_snapshot)
    if not timeline.get_timeline(project_id)['revision']:
        try:timeline.save_timeline(project_id,0,document)
        except timeline.RevisionConflict:pass
