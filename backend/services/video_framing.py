"""Conservative detection of persistent encoded black borders, never edits sources."""
import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np

from ..core.config import settings
from .media_probe import probe_media


def persistent_bounds(frames):
    """A border must be black in every informative sample, not just a dark shot."""
    usable=[f for f in frames if np.percentile(f,99)>35]
    if len(usable)<3:
        return None
    height,width=usable[0].shape
    rows=np.logical_and.reduce([(f.mean(axis=1)<8)&(np.percentile(f,98,axis=1)<16) for f in usable])
    cols=np.logical_and.reduce([(f.mean(axis=0)<8)&(np.percentile(f,98,axis=0)<16) for f in usable])
    ry=np.flatnonzero(~rows);cx=np.flatnonzero(~cols)
    if not ry.size or not cx.size:
        return None
    top,bottom=int(ry[0]),height-int(ry[-1])-1
    left,right=int(cx[0]),width-int(cx[-1])-1
    # Only conventional, approximately symmetric letterbox/pillarbox borders.
    if min(top,bottom)<2 or abs(top-bottom)>max(4,height*.04) or top+bottom>height*.55:
        top=bottom=0
    if min(left,right)<2 or abs(left-right)>max(4,width*.04) or left+right>width*.55:
        left=right=0
    return (left,top,width-right,height-bottom) if left+right+top+bottom else None


def content_rect(path):
    path=Path(path).resolve()
    stat=path.stat()
    key=hashlib.sha256(f'border-v1|{path}|{stat.st_size}|{stat.st_mtime_ns}'.encode()).hexdigest()[:28]
    cache=settings.path('cache','content-framing')/f'{key}.json'
    if cache.exists():
        return json.loads(cache.read_text(encoding='utf8'))
    probe=probe_media(path)
    width,height=probe['width'],probe['height']
    result={'source_width':width,'source_height':height,'x':0,'y':0,'width':width,'height':height,'cropped':False}
    sample_width=min(320,width)
    sample_height=max(2,round(height*sample_width/width/2)*2)
    frames=[]
    duration=float(probe.get('duration') or 0)
    for fraction in (.05,.15,.25,.35,.5,.65,.75,.85,.95):
        proc=subprocess.run([settings.ffmpeg_bin,'-v','error','-ss',str(duration*fraction),'-i',str(path),
                             '-frames:v','1','-vf',f'scale={sample_width}:{sample_height},format=gray',
                             '-f','rawvideo','pipe:1'],capture_output=True,timeout=30)
        if proc.returncode==0 and len(proc.stdout)==sample_width*sample_height:
            frames.append(np.frombuffer(proc.stdout,dtype=np.uint8).reshape(sample_height,sample_width))
    bounds=persistent_bounds(frames)
    if bounds:
        left,top,right,bottom=bounds
        x=int(np.ceil(left*width/sample_width/2))*2
        y=int(np.ceil(top*height/sample_height/2))*2
        end_x=int(np.floor(right*width/sample_width/2))*2
        end_y=int(np.floor(bottom*height/sample_height/2))*2
        result.update(x=x,y=y,width=end_x-x,height=end_y-y,cropped=True)
    cache.write_text(json.dumps(result),encoding='utf8')
    return result


def crop_filter(rect):
    return f"crop={rect['width']}:{rect['height']}:{rect['x']}:{rect['y']}," if rect['cropped'] else ''


def manual_bounds(rect, top=0, bottom=0, left=0, right=0):
    """Percent crops follow automatic borders, aligned to chroma-safe pixels."""
    result=dict(rect)
    l=int(rect['width']*left/100/2)*2;r=int(rect['width']*right/100/2)*2
    t=int(rect['height']*top/100/2)*2;b=int(rect['height']*bottom/100/2)*2
    result.update(x=rect['x']+l,y=rect['y']+t,width=max(2,rect['width']-l-r),height=max(2,rect['height']-t-b),
                  cropped=rect['cropped'] or bool(l+r+t+b))
    return result
