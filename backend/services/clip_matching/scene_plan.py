"""Cover narration with explicit shots; never read through a detected cut."""
from ...core import repo
from ..rendering.ffmpeg_renderer import Clip


def plan_segment(project_id,segment_id,candidates,duration,framing,manual_id=None,used=None):
    used=used if used is not None else set()
    ids=[manual_id] if manual_id else list(dict.fromkeys(c.scene_id for c in candidates))
    clips=[];plan=[];remaining=duration
    for sid in ids:
        if remaining<.001:break
        scene=repo.get_scene(sid)
        if not scene or scene['project_id']!=project_id:raise ValueError('La escena no pertenece al proyecto')
        media=repo.get_media(scene['media_id'])
        if not media or media['project_id']!=project_id:raise ValueError('No se encuentra el video de la escena')
        start=float(scene['start_time']);limit=min(float(scene['end_time']),float(media['duration']))
        length=min(remaining,limit-start)
        if length<.1:continue
        clips.append(Clip(media['path'],start,start+length,mode=framing,duration=length))
        plan.append({'scene_id':sid,'start':start,'end':start+length,'duration':length,'held_seconds':0,'manual':bool(manual_id),'reused':sid in used})
        remaining-=length;used.add(sid)
    if not clips:raise ValueError(f'No hay planos utilizables para el segmento {segment_id}')
    if remaining>.001:
        clips[-1].duration+=remaining
        plan[-1]['duration']+=remaining;plan[-1]['held_seconds']=round(remaining,3)
    return clips,plan
