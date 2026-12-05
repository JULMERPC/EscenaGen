"""Render a technical script from bounded source scenes, without synthesizing voice."""
import logging
import uuid
from pathlib import Path

from ..core import repo
from ..core.config import settings
from ..models.timeline import Timeline
from . import timeline_service as timeline

logger=logging.getLogger(__name__)


def generate_original(project_id,draft,matches,music=None,framing='blur',progress=None,script_id=None):
    used=set();cuts=[]
    for segment,match in zip(draft.segments,matches):
        remaining=segment.target_duration
        manual=draft.selections.get(str(segment.id))
        candidates=[manual] if manual else [c.scene_id for c in match.candidates]
        for scene_id in candidates:
            if remaining<.1:break
            if not manual and scene_id in used:continue
            scene=repo.get_scene(scene_id)
            if not scene or scene['project_id']!=project_id:raise ValueError('La escena no pertenece al proyecto')
            source=repo.get_media(scene['media_id'])
            if not source or not source.get('audio_streams'):
                if manual:raise ValueError('La escena elegida no contiene audio original. Selecciona otra escena.')
                continue
            length=min(remaining,scene['end_time']-scene['start_time'])
            if length<.1:continue
            asset=timeline.register_asset(project_id,source['path'],source['filename'])
            cuts.append({'id':uuid.uuid4().hex,'asset_id':asset['id'],'start':scene['start_time'],
                         'end':scene['start_time']+length,'framing':framing,'source_volume':1})
            remaining-=length;used.add(scene_id)
    if not cuts:raise ValueError('No hay escenas con audio original disponibles. Revisa las escenas elegidas.')
    payload={'clips':cuts,'output_format':repo.get_project(project_id).get('output_format','vertical'),'duck_music':bool(music)}
    if music:
        path=Path(music);path=path if path.is_absolute() else settings.root/path
        item=timeline.register_asset(project_id,path,path.name,'audio')
        payload['music']={'asset_id':item['id'],'volume':.15}
    document=Timeline.model_validate(payload)
    result=timeline.export_timeline(project_id,{'revision':0,'timeline':document.model_dump()},progress,record_generation=False)
    result.pop('timeline_revision',None)
    from .generation_montage import store
    store(project_id,result['id'],document,script_id,script_snapshot=draft.model_dump())
    if not timeline.get_timeline(project_id)['revision']:
        try:timeline.save_timeline(project_id,0,document)
        except timeline.RevisionConflict:logger.info('Se conservó un montaje creado durante la generación')
    return {**result,'video_mode':'original','voice':None,'narration_imported':False,'alignment':'source_audio',
            'requested_duration':sum(s.target_duration for s in draft.segments),
            'notes':f"Montaje original: {result['duration']:.1f} s con los planos disponibles, frente a {sum(s.target_duration for s in draft.segments):.1f} s previstos. Se respetaron sus límites y no se sintetizó narración."}
