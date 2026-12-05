import subprocess

import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.models.timeline import TimelineClip
from backend.services import timeline_service
from backend.services.rendering.ffmpeg_renderer import Clip,render_vertical
from backend.services.video_framing import content_rect,manual_bounds


def test_manual_crop_handles_borders_present_in_only_part_of_a_video(tmp_path):
    source=tmp_path/'changing-bars.mp4'
    subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i','color=red:s=240x100:d=1:r=24',
                    '-f','lavfi','-i','color=yellow:s=240x160:d=1:r=24','-filter_complex',
                    '[0:v]pad=240:160:0:30:black[a];[a][1:v]concat=n=2:v=1:a=0[out]',
                    '-map','[out]','-c:v','libx264',str(source)],check=True)
    assert not content_rect(source)['cropped']
    out=tmp_path/'manual.mp4'
    render_vertical([Clip(str(source),.1,.8,mode='blur',crop_top=18.75,crop_bottom=18.75,scale=1.3,position_x=10)],out,width=96,height=160,codec='libx264')
    raw=subprocess.run(['ffmpeg','-v','error','-ss','0.2','-i',str(out),'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','pipe:1'],capture_output=True,check=True).stdout
    frame=np.frombuffer(raw,np.uint8).reshape(160,96,3)
    assert frame[:,:,0].mean(axis=1).min()>180 # no black bands in foreground or background


def test_transform_round_trip_and_limits(timeline_project):
    client,project,source=timeline_project
    clip={'id':'frame','asset_id':source['id'],'start':0,'end':1,'scale':1.5,'position_x':20,'position_y':-10,'crop_top':5,'crop_bottom':8}
    url=f'/api/projects/{project}/timeline'
    result=client.put(url,json={'revision':0,'timeline':{'clips':[clip]}})
    assert result.status_code==200,result.text
    kept=client.get(url).json()['timeline']['clips'][0]
    for k in ('scale','position_x','position_y','crop_top','crop_bottom'):assert kept[k]==clip[k]
    assert client.get(url+'/history/1').json()['timeline']['clips'][0]['scale']==1.5
    for field,value in [('scale',5),('position_x',101),('crop_top',46)]:
        with pytest.raises(ValueError):TimelineClip.model_validate({**clip,field:value})


from backend.tests.test_timeline import timeline_project
