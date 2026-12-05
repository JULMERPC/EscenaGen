import io
import json
import subprocess

import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from backend.core import repo
from backend.core.config import settings
from backend.main import app
from backend.models.timeline import Timeline
from backend.services import timeline_service as service
from backend.services.media_probe import probe_media


@pytest.fixture
def timeline_project(tmp_path):
    with TestClient(app) as client:
        p = client.post('/api/projects', json={'name':'Editor test','work_title':'Editor'}).json()
        video = tmp_path/'source.mp4'
        subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i','color=red:s=160x240:r=30:d=2',
                        '-f','lavfi','-i','sine=frequency=440:duration=2','-c:v','libx264','-c:a','aac','-shortest',str(video)], check=True)
        source = service.register_asset(p['id'], video, 'source')
        yield client, p['id'], source


def test_timeline_validation_revision_and_project_isolation(timeline_project):
    client, project, source = timeline_project
    url=f'/api/projects/{project}/timeline'
    clip={'id':'cut','asset_id':source['id'],'start':0,'end':1,'source_volume':1}
    payload={'revision':0,'timeline':{'clips':[clip]}}
    saved=client.put(url,json=payload)
    assert saved.status_code==200 and saved.json()['revision']==1
    assert client.put(url,json=payload).status_code==409
    assert client.get(url).json()['timeline']['clips'][0]['source_volume']==1
    other=client.post('/api/projects',json={'name':'Other','work_title':'Other'}).json()['id']
    assert client.get(f'/api/projects/{other}/timeline/assets/{source["id"]}/file').status_code==404
    assert client.put(f'/api/projects/{other}/timeline',json=payload).status_code==422
    for bad in [dict(clip,start=-1),dict(clip,end=3),dict(clip,end=0),dict(clip,start=float('inf'))]:
        if bad['start']==float('inf'):continue  # JSON does not allow infinity.
        assert client.put(url,json={'revision':1,'timeline':{'clips':[bad]}}).status_code==422
    with pytest.raises(ValueError):
        Timeline.model_validate({'clips':[dict(clip,start=float('inf'))]})
    assert client.put(url,json={'revision':1,'timeline':{'clips':[clip], 'captions':[{'id':'s','start':0,'end':2,'text':'Outside'}]}}).status_code==422
    assert client.put(url,json={'revision':1,'timeline':{'clips':[clip,clip]}}).status_code==422


def test_audio_upload_waveform_and_sound_effects(timeline_project):
    client,project,source=timeline_project
    url=f'/api/projects/{project}/timeline'
    buffer=io.BytesIO();sf.write(buffer,np.sin(np.arange(24000)*2*np.pi*880/24000)*.2,24000,format='WAV')
    uploaded=client.post(f'{url}/assets',files={'file':('beep.wav',buffer.getvalue(),'audio/wav')})
    assert uploaded.status_code==200,uploaded.text
    audio=uploaded.json()
    wave=client.get(f'{url}/assets/{audio["id"]}/waveform').json()
    assert len(wave['peaks'])==240 and max(wave['peaks'])>.1
    payload={'clips':[{'id':'c','asset_id':source['id'],'start':0,'end':1}],
             'effects':[{'id':'beep','asset_id':audio['id'],'offset':.4,'duration':.3,'volume':.5}]}
    assert client.put(url,json={'revision':0,'timeline':payload}).status_code==200
    assert client.post(f'{url}/assets',files={'file':('bad.wav',b'invalid','audio/wav')}).status_code==400
    for preset in ('beep', 'hit', 'riser'):
        generated=client.post(f'{url}/effects/{preset}')
        assert generated.status_code==200,generated.text
        assert service.audio_info(generated.json()['path'])['duration'] > .5


def test_export_preserves_picture_cuts_audio_offsets_and_full_duration(timeline_project,tmp_path,monkeypatch):
    _,project,source=timeline_project
    beep=tmp_path/'beep.wav';sf.write(beep,np.ones(24000)*.1,24000)
    sound=service.register_asset(project,beep,'beep','audio')
    doc=Timeline.model_validate({'clips':[{'id':'second','asset_id':source['id'],'start':1,'end':1.7,'source_volume':.2},
                                         {'id':'first','asset_id':source['id'],'start':0,'end':.3}],
                                 'effects':[{'id':'sfx','asset_id':sound['id'],'offset':.5,'source_start':0,'duration':.2,'fade_out':0}]})
    mixed=tmp_path/'mix.wav';service._mix_audio(project,doc,mixed,1)
    data,sr=sf.read(mixed)
    assert len(data)/sr==pytest.approx(1,abs=.02)
    # Sound from the first source cut only, then silence; the effect adds a DC offset at .5 s.
    assert np.abs(data[:int(.2*sr)]).mean()>.001
    assert data[int(.52*sr):int(.65*sr)].mean()>.08
    assert np.abs(data[int(.8*sr):]).max()<.001
    monkeypatch.setattr(settings,'render_width',160);monkeypatch.setattr(settings,'render_height',240)
    result=service.export_timeline(project,{'revision':3,'timeline':doc.model_dump()})
    assert result['timeline_revision']==3 and result['duration']==pytest.approx(1,abs=.1)
    assert probe_media(result['path'])['audio_streams']==1
    assert any(r['id']==result['id'] for r in repo.list_renders(project))
    from backend.services import generation_montage
    assert generation_montage.prepare(project,result['id'],0)['timeline']==doc.model_dump()


def test_seed_keeps_manual_edits_and_from_render_has_attached_audio(timeline_project):
    client,project,source=timeline_project
    repo.save_render(project,source['path'])
    response=client.post(f'/api/projects/{project}/timeline/from-render')
    assert response.status_code==200
    doc=response.json()['timeline']
    assert doc['clips'][0]['source_volume']==1 and doc['narration'] is None
    assert client.post(f'/api/projects/{project}/timeline/from-render').status_code==409
    assert service.seed_generated(project,[],None,[]) is None


def test_fractional_cuts_do_not_accumulate_frame_drift(timeline_project,monkeypatch):
    _,project,source=timeline_project
    monkeypatch.setattr(settings,'render_width',160);monkeypatch.setattr(settings,'render_height',240)
    doc=Timeline.model_validate({'clips':[{'id':str(i),'asset_id':source['id'],'start':0,'end':.15} for i in range(12)]})
    result=service.export_timeline(project,{'revision':1,'timeline':doc.model_dump()})
    assert result['duration']==pytest.approx(1.8,abs=.04)
