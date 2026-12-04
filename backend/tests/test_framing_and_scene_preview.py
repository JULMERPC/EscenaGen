import json
import subprocess

import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.core import repo
from backend.core.config import settings
from backend.models.intelligence import ScriptDraft
from backend.services.clip_matching import matcher
from backend.services.media_probe import probe_media, sha256_file
from backend.services.rendering.ffmpeg_renderer import Clip, render_vertical
from backend.services.video_framing import content_rect, persistent_bounds


def test_border_detection_requires_persistent_bright_samples_and_ignores_dark_frames():
    frames=[]
    for value in (80,140,220):
        frame=np.zeros((160,240),np.uint8);frame[30:130]=value;frames.append(frame)
    frames.append(np.zeros((160,240),np.uint8))
    assert persistent_bounds(frames)==(0,30,240,130)
    assert persistent_bounds([np.zeros((160,240),np.uint8)]*9) is None
    assert persistent_bounds(frames[:2]) is None
    frames.append(np.full((160,240),100,np.uint8))
    assert persistent_bounds(frames) is None


def test_asymmetric_dark_composition_is_not_removed():
    frame=np.full((160,240),80,np.uint8);frame[:40]=0
    assert persistent_bounds([frame]*5) is None


@pytest.fixture
def padded_source(tmp_path):
    path=tmp_path/'letterboxed.mp4'
    subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i','color=red:s=240x100:d=1:r=24',
                    '-f','lavfi','-i','color=blue:s=240x100:d=1:r=24','-filter_complex',
                    '[0:v][1:v]concat=n=2:v=1:a=0,pad=240:160:0:30:black[out]',
                    '-map','[out]','-c:v','libx264','-pix_fmt','yuv420p',str(path)],check=True)
    return path


def test_render_removes_encoded_borders_before_creating_blurred_background(padded_source,tmp_path):
    rect=content_rect(padded_source)
    assert rect['cropped'] and rect['y']==30 and rect['height']==100
    assert content_rect(padded_source)==rect
    out=tmp_path/'render.mp4'
    render_vertical([Clip(str(padded_source),0,.5,mode='blur')],out,width=120,height=200,codec='libx264')
    raw=subprocess.run(['ffmpeg','-v','error','-ss','0.2','-i',str(out),'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','pipe:1'],check=True,capture_output=True).stdout
    image=np.frombuffer(raw,np.uint8).reshape(200,120,3)
    assert np.min(image[:,:,0].mean(axis=1))>150
    assert probe_media(padded_source)['height']==160 # source was never changed


def test_scene_preview_shows_correct_cut_and_rejects_other_projects(padded_source):
    with TestClient(app) as client:
        project=client.post('/api/projects',json={'name':'Preview','work_title':'Preview'}).json()['id']
        other=client.post('/api/projects',json={'name':'Other','work_title':'Other'}).json()['id']
        media=repo.add_media(project,str(padded_source),padded_source.name,sha256_file(padded_source),probe_media(padded_source))
        repo.replace_scenes(project,media['id'],[{'index':0,'start':1,'end':2,'duration':1}])
        scene=repo.list_scenes(project)[0]
        response=client.get(f'/api/projects/{project}/scenes/{scene["id"]}/preview')
        assert response.status_code==200 and response.headers['content-type']=='video/mp4'
        preview=settings.path('cache','test-preview')/'result.mp4';preview.write_bytes(response.content)
        info=probe_media(preview)
        assert info['duration']==pytest.approx(1,abs=.1)
        assert info['width']/info['height']==pytest.approx(2.4,abs=.05)
        data=subprocess.run(['ffmpeg','-v','error','-i',str(preview),'-frames:v','1','-vf','scale=1:1','-pix_fmt','rgb24','-f','rawvideo','pipe:1'],check=True,capture_output=True).stdout
        assert data[2]>180 and data[0]<50 # the second, blue shot
        assert client.get(f'/api/projects/{other}/scenes/{scene["id"]}/preview').status_code==404
        source=client.get(f'/api/projects/{project}/timeline').json()['assets'][0]
        framing=client.get(f'/api/projects/{project}/timeline/assets/{source["id"]}/framing').json()
        assert framing['cropped'] and framing['height']==100


def test_matches_are_persisted_and_invalidated_when_narration_changes(padded_source,monkeypatch):
    monkeypatch.setattr(matcher.clip_encoder,'search_scenes',lambda *a,**k:(_ for _ in ()).throw(ValueError('No embeddings')))
    with TestClient(app) as client:
        p=client.post('/api/projects',json={'name':'Matches','work_title':'Matches'}).json()['id']
        media=repo.add_media(p,str(padded_source),padded_source.name,sha256_file(padded_source),probe_media(padded_source))
        repo.replace_scenes(p,media['id'],[{'index':0,'start':0,'end':1,'duration':1}])
        scene=repo.list_scenes(p)[0];repo.update_scene_transcript(scene['id'],'Una ciudad destruida')
        draft={'title':'T','hook':'H','segments':[{'id':1,'narration':'Una ciudad destruida','visual_query_en':'a destroyed city'}]}
        client.put(f'/api/projects/{p}/script',json=draft)
        matches=client.post(f'/api/projects/{p}/script/match',json={})
        assert matches.status_code==200,matches.text
        saved=client.get(f'/api/projects/{p}/script').json()['payload']
        assert saved['matches']['1']==scene['id'] and saved['match_details']['1']['method']=='text'
        same=client.put(f'/api/projects/{p}/script',json=saved).json()['payload']
        assert same['matches']['1']==scene['id']
        saved['segments'][0]['narration']='Una historia completamente distinta'
        changed=client.put(f'/api/projects/{p}/script',json=saved).json()['payload']
        assert changed['matches']=={} and changed['match_details']=={}
        fallback=matcher.match_script(p,ScriptDraft.model_validate(changed))[0].candidates[0]
        assert fallback.match_method=='fallback'
