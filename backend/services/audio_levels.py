import json
import math
import subprocess
from . import timeline_service as timeline
from ..core.config import settings


def balance_voice(project_id,document):
    timeline.validate(project_id,document)
    voice=document.narration
    if not voice:raise ValueError('Carga una narración separada para equilibrar su volumen.')
    source=timeline.asset(project_id,voice.asset_id)
    duration=min(600,voice.duration or 600,source['duration']-voice.source_start)
    result=subprocess.run([settings.ffmpeg_bin,'-hide_banner','-nostats','-ss',str(voice.source_start),'-t',str(duration),'-i',source['path'],
                           '-af','loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json','-f','null','-'],capture_output=True,text=True,timeout=120)
    if result.returncode:raise ValueError('No se pudo medir el nivel de la narración.')
    raw=result.stderr[result.stderr.rfind('{'):result.stderr.rfind('}')+1]
    data=json.loads(raw);loudness=float(data['input_i']);peak=float(data['input_tp'])
    if not math.isfinite(loudness) or not math.isfinite(peak):return {'volume':voice.volume,'note':'No se detectó voz con nivel medible; se conserva el volumen.'}
    gain=min(2,10**((-16-loudness)/20),10**((-1.5-peak)/20))
    return {'volume':round(max(0,gain),3),'measured_lufs':loudness,'note':'Nivel de voz ajustado con límite de pico. Puedes deshacer este cambio.'}
