"""Project-owned media registry, revisioned edits and deterministic FFmpeg exports."""
import json
import logging
import subprocess
import uuid
from pathlib import Path

from ..core import repo
from ..core.config import settings
from ..core.db import db
from ..models.timeline import Timeline
from .media_probe import probe_media
from .rendering.ffmpeg_renderer import Clip, render_vertical
from .subtitles.generator import write_ass


class RevisionConflict(ValueError):
    pass


def audio_info(path):
    proc = subprocess.run([settings.ffprobe_bin, '-v', 'error', '-show_entries',
                           'format=duration:stream=codec_type,channels', '-of', 'json', str(path)],
                          check=True, capture_output=True, text=True, timeout=30)
    info = json.loads(proc.stdout)
    if not any(s['codec_type'] == 'audio' for s in info.get('streams', [])):
        raise ValueError('El archivo no contiene audio')
    duration = float(info['format']['duration'])
    if not 0 < duration <= 86400:
        raise ValueError('La duración del audio no es válida')
    audio=next(s for s in info['streams'] if s['codec_type']=='audio')
    return {'duration': duration,'channels':audio.get('channels',1)}


def register_asset(project_id, path, name, kind='video', duration=None):
    path = str(Path(path).resolve())
    with db() as conn:
        row = conn.execute('SELECT * FROM timeline_assets WHERE project_id=? AND path=?', (project_id, path)).fetchone()
        if row:
            return dict(row)
        if duration is None:
            duration = audio_info(path)['duration'] if kind == 'audio' else probe_media(Path(path))['duration']
        asset_id = uuid.uuid4().hex
        conn.execute('INSERT INTO timeline_assets(id,project_id,path,name,kind,duration) VALUES(?,?,?,?,?,?)',
                     (asset_id, project_id, path, name, kind, duration))
        return dict(conn.execute('SELECT * FROM timeline_assets WHERE id=?', (asset_id,)).fetchone())


def assets(project_id):
    for media in repo.list_media(project_id):
        register_asset(project_id, media['path'], media['filename'], duration=media['duration'])
    with db() as conn:
        return [dict(row) for row in conn.execute('SELECT * FROM timeline_assets WHERE project_id=? ORDER BY rowid', (project_id,))]


def asset(project_id, asset_id):
    with db() as conn:
        row = conn.execute('SELECT * FROM timeline_assets WHERE project_id=? AND id=?', (project_id, asset_id)).fetchone()
    if row is None:
        raise ValueError('El recurso no pertenece a este proyecto')
    item = dict(row)
    if not Path(item['path']).is_file():
        raise ValueError('Falta el archivo de un recurso de la línea de tiempo')
    return item


def get_timeline(project_id):
    with db() as conn:
        row = conn.execute('SELECT revision,payload FROM timelines WHERE project_id=?', (project_id,)).fetchone()
    return {'revision': row['revision'], 'timeline': Timeline.model_validate_json(row['payload']).model_dump()} if row else {'revision': 0, 'timeline': Timeline().model_dump()}


def validate(project_id, timeline):
    total = sum(c.end-c.start for c in timeline.clips)
    if total > 600:
        raise ValueError('La línea de tiempo admite hasta 10 minutos')
    ids = [c.id for c in timeline.clips] + [c.id for c in timeline.captions] + [c.id for c in timeline.effects]
    if len(ids) != len(set(ids)):
        raise ValueError('Los identificadores de clips y subtítulos deben ser únicos')
    for clip in timeline.clips:
        source = asset(project_id, clip.asset_id)
        if source['kind'] != 'video' or clip.end > source['duration'] + .04:
            raise ValueError('El recorte excede la duración del video de origen')
        if clip.source_volume:
            audio_info(source['path'])
    for track in (timeline.narration, timeline.music, *timeline.effects):
        if track:
            source = asset(project_id, track.asset_id)
            if track.source_start >= source['duration']:
                raise ValueError('El inicio del audio excede su duración')
            if source['kind'] == 'video':
                audio_info(source['path'])
    if any(c.end > total + .04 for c in timeline.captions):
        raise ValueError('Hay subtítulos fuera de la duración del montaje; ajusta sus tiempos')
    return total


def save_timeline(project_id, revision, timeline):
    validate(project_id, timeline)
    with db() as conn:
        # Acquire the write lock before reading the revision (two tabs can save).
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute('SELECT revision FROM timelines WHERE project_id=?', (project_id,)).fetchone()
        current = row['revision'] if row else 0
        if revision != current:
            raise RevisionConflict('La línea de tiempo cambió en otra ventana. Recarga antes de guardar.')
        conn.execute('INSERT INTO timelines(project_id,revision,payload) VALUES(?,?,?) ON CONFLICT(project_id) DO UPDATE SET revision=excluded.revision,payload=excluded.payload',
                     (project_id, current+1, timeline.model_dump_json()))
    return {'revision': current+1, 'timeline': timeline.model_dump()}


def seed_generated(project_id, clips, narration_path, captions, music=None):
    """Expose generated source cuts, rather than an already burned final MP4."""
    if get_timeline(project_id)['revision']:
        return  # Never replace manual edits on a subsequent generation.
    if any(c.duration and c.duration > c.end-c.start+.04 for c in clips):
        # A generated freeze frame cannot be represented as a source trim.
        # The user can import that final render without losing its hold frames.
        return
    timeline_clips = []
    for clip in clips:
        source = register_asset(project_id, clip.path, Path(clip.path).name)
        timeline_clips.append({'id': uuid.uuid4().hex, 'asset_id': source['id'], 'start': clip.start,
                               'end': min(clip.end, source['duration']), 'framing': clip.mode})
    nar = register_asset(project_id, narration_path, 'Narración generada', 'audio')
    length = sum(c['end']-c['start'] for c in timeline_clips)
    lines = [dict(id=uuid.uuid4().hex, start=c['start'], end=min(c['end'], length), text=c['text'])
             for c in captions if c['start'] < length]
    payload = {'clips': timeline_clips, 'narration': {'asset_id': nar['id']}, 'captions': lines}
    if music:
        mus_path = Path(music)
        if not mus_path.is_absolute(): mus_path = settings.root / mus_path
        mus = register_asset(project_id, mus_path, mus_path.name, 'audio')
        payload['music'] = {'asset_id': mus['id'], 'volume': .22, 'fade_in': .3, 'fade_out': 1}
    return save_timeline(project_id, 0, Timeline.model_validate(payload))


def _mix_audio(project_id, timeline, output, duration):
    from .audio_mix import speech_ranges,duck_expression
    envelope=duck_expression(speech_ranges(timeline,duration,lambda aid:asset(project_id,aid)['duration']),timeline.duck_level) if timeline.duck_music else None
    tracks = [(name, track) for name, track in [('narration', timeline.narration), ('music', timeline.music)] if track and not track.muted]
    tracks.extend(('effect', track) for track in timeline.effects if not track.muted)
    from ..models.timeline import AudioTrack
    cursor = 0
    for clip in timeline.clips:
        source = asset(project_id, clip.asset_id)
        if clip.source_volume and probe_media(Path(source['path'])).get('audio_streams'):
            tracks.append(('source', AudioTrack(asset_id=clip.asset_id, source_start=clip.start,
                                               offset=cursor, volume=clip.source_volume, fade_out=0, duration=clip.end-clip.start)))
        cursor += clip.end-clip.start
    cmd = [settings.ffmpeg_bin, '-v', 'error', '-y', '-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo']
    filters, names = [], ['[0:a]']
    channels={}
    for index, (name, track) in enumerate(tracks, 1):
        source = asset(project_id, track.asset_id)
        if name == 'music': cmd += ['-stream_loop', '-1']
        cmd += ['-ss', str(track.source_start), '-i', source['path']]
        available = min(duration-track.offset, source['duration']-track.source_start) if name != 'music' else duration-track.offset
        if track.duration is not None:
            available = min(available, track.duration)
        if available <= 0:
            filters.append(f'[{index}:a]anullsink')
            continue
        fade_in, fade_out = min(track.fade_in, available), min(track.fade_out, available)
        if source['path'] not in channels:
            channels[source['path']]=audio_info(source['path'])['channels']
        # Center mono voices/effects at their selected gain while retaining
        # independent left/right content from stereo trailers and music.
        layout='pan=stereo|c0=c0|c1=c0' if channels[source['path']]==1 else 'aformat=channel_layouts=stereo'
        chain = f'[{index}:a]atrim=duration={available},asetpts=PTS-STARTPTS,{layout},volume={track.volume}'
        if fade_in > 0:
            chain += f',afade=t=in:d={fade_in}'
        if fade_out > 0:
            chain += f',afade=t=out:st={available-fade_out}:d={fade_out}'
        chain+=f',adelay={round(track.offset*1000)}:all=1'
        if name=='music' and envelope:chain+=f",volume='{envelope}':eval=frame"
        filters.append(chain+f'[a{index}]')
        names.append(f'[a{index}]')
    filters.append(''.join(names)+f'amix=inputs={len(names)}:duration=first:normalize=0,atrim=duration={duration},alimiter=limit=0.95:level=0:latency=1[out]')
    cmd += ['-filter_complex', ';'.join(filters), '-map', '[out]', '-t', str(duration), '-ar', '48000', '-ac', '2', '-c:a', 'pcm_s16le', str(output)]
    subprocess.run(cmd, check=True, capture_output=True, timeout=600)


def export_timeline(project_id, snapshot, progress=None, record_generation=True):
    timeline = Timeline.model_validate(snapshot['timeline'])
    duration = validate(project_id, timeline)
    from .output_format import dimensions
    width,height=dimensions(timeline.output_format)
    if not timeline.clips:
        raise ValueError('Añade al menos un plano a la línea de tiempo')
    token = uuid.uuid4().hex[:8]
    folder = settings.path('projects', project_id, 'timeline-exports', token)
    progress and progress('Preparando el audio de la línea de tiempo', .1)
    # Round cumulative boundaries, rather than every clip independently, to
    # avoid accumulating a frame of drift on each fractional-second cut.
    frame_rate = settings.render_fps
    duration = round(duration*frame_rate)/frame_rate
    mixed = folder / 'mix.wav'
    _mix_audio(project_id, timeline, mixed, duration)
    ass = None
    if timeline.captions and timeline.caption_style.enabled:
        style = timeline.caption_style
        ass = write_ass([c.model_dump() for c in timeline.captions], folder/'captions.ass',
                        font_size=round(style.font_size*height/1920), margin_v=round(style.margin_v*height/1920), highlight_words=style.highlight,width=width,height=height)
    cuts, cursor, frames = [], 0.0, 0
    for c in timeline.clips:
        cursor += c.end-c.start
        boundary = round(cursor*frame_rate)
        cuts.append(Clip(asset(project_id,c.asset_id)['path'], c.start, c.end, mode=c.framing,
                         duration=(boundary-frames)/frame_rate,**{key:getattr(c,key) for key in ('scale','position_x','position_y','crop_top','crop_bottom','crop_left','crop_right')}))
        frames = boundary
    progress and progress('Renderizando el montaje editado', .3)
    result = render_vertical(cuts, settings.path('output')/f'{project_id}_timeline_{token}.mp4', narration=str(mixed), subtitles=str(ass) if ass else None, normalize_narration=False,width=width,height=height)
    render = repo.save_render(project_id, result['path'])
    repo.set_project_status(project_id, 'rendered')
    (folder/'timeline.json').write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding='utf8')
    if record_generation:
        try:
            from .generation_montage import store
            store(project_id,render['id'],timeline)
        except Exception:
            logging.getLogger(__name__).exception('El video se exportó, pero no se pudo conservar su copia editable')
    return {**result, 'id': render['id'], 'timeline_revision': snapshot['revision']}
