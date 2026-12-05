import copy
import subprocess

import numpy as np
import pytest
import soundfile as sf

from backend.core import repo
from backend.models.timeline import Timeline
from backend.services import generation_montage as generation,timeline_service as timeline
from backend.services.media_probe import probe_media
from backend.services.rendering.ffmpeg_renderer import Clip
from backend.tests.test_timeline import timeline_project


def saved_script(client,project):
    return client.put(f'/api/projects/{project}/script',json={'title':'Editor','hook':'Pregunta','segments':[{'id':1,'narration':'Texto original','target_duration':1}]}).json()


def snapshot(project,source):
    return Timeline.model_validate({'clips':[{'id':'new-a','asset_id':source['id'],'start':0,'end':.5,'scale':1.4,'crop_top':10},
                                             {'id':'new-b','asset_id':source['id'],'start':1,'end':1.5}],
                                    'captions':[{'id':'subtitle','start':.1,'end':.8,'text':'Editable'}]})


def test_loading_generation_is_a_draft_and_only_explicit_save_creates_history(timeline_project):
    client,p,source=timeline_project;url=f'/api/projects/{p}/timeline';script=saved_script(client,p)
    old={'clips':[{'id':'old','asset_id':source['id'],'start':0,'end':1.5}]}
    assert client.put(url,json={'revision':0,'timeline':old}).status_code==200
    render=repo.save_render(p,source['path']);document=snapshot(p,source);generation.store(p,render['id'],document,script['id'])
    before=client.get(url).json();history=client.get(url+'/history').json()
    response=client.post(url+f"/generations/{render['id']}/load",json={'revision':1,'script_id':script['id'],'script':script['payload']})
    assert response.status_code==200,response.text
    assert response.json()['timeline']==document.model_dump()
    assert client.get(url).json()==before and client.get(url+'/history').json()==history
    assert client.put(url,json={'revision':1,'timeline':response.json()['timeline']}).json()['revision']==2
    assert len(client.get(url+'/history').json())==len(history)+1
    assert client.get(url+'/history/1').json()['timeline']['clips'][0]['id']=='old'


def test_render_ownership_revision_and_changed_script_are_checked(timeline_project):
    client,p,source=timeline_project;url=f'/api/projects/{p}/timeline';script=saved_script(client,p)
    render=repo.save_render(p,source['path']);generation.store(p,render['id'],snapshot(p,source),script['id'])
    assert client.get(url+'/generations').json()[0]['matches_current_script']
    assert client.post(url+f"/generations/{render['id']}/load",json={'revision':9}).status_code==409
    edited=copy.deepcopy(script['payload']);edited['segments'][0]['narration']='Nueva narración sin guardar'
    assert client.post(url+f"/generations/{render['id']}/load",json={'revision':0,'script_id':script['id'],'script':edited}).status_code==409
    client.put(f'/api/projects/{p}/script',json=edited)
    assert not client.get(url+'/generations').json()[0]['matches_current_script']
    # A deliberately selected old export remains available independently of the current script.
    assert client.post(url+f"/generations/{render['id']}/load",json={'revision':0}).status_code==200
    other=client.post('/api/projects',json={'name':'Other','work_title':'Other'}).json()['id']
    assert client.get(f'/api/projects/{other}/timeline/generations').json()==[]
    assert client.post(f"/api/projects/{other}/timeline/generations/{render['id']}/load",json={'revision':0}).status_code==404
    with pytest.raises(ValueError,match='pertenece'):
        generation.store(other,render['id'],Timeline(),None)


def test_render_retains_original_script_fingerprint_during_concurrent_edits(timeline_project):
    client,p,source=timeline_project;script=saved_script(client,p);render=repo.save_render(p,source['path'])
    original=copy.deepcopy(script['payload']);edited=copy.deepcopy(original);edited['segments'][0]['narration']='Edición mientras se exportaba'
    client.put(f'/api/projects/{p}/script',json=edited)
    generation.store(p,render['id'],snapshot(p,source),script['id'],script_snapshot=original)
    assert not generation.list_generations(p)[0]['matches_current_script']


def test_snapshot_is_immutable_and_missing_sources_do_not_modify_editor(timeline_project):
    client,p,source=timeline_project;document=snapshot(p,source);render=repo.save_render(p,source['path'])
    generation.store(p,render['id'],document);generation.store(p,render['id'],document)
    modified=document.model_copy(deep=True);modified.clips[0].scale=2
    with pytest.raises(ValueError,match='ya está guardada'):generation.store(p,render['id'],modified)
    from pathlib import Path
    Path(source['path']).unlink()
    result=client.post(f"/api/projects/{p}/timeline/generations/{render['id']}/load",json={'revision':0})
    assert result.status_code==422
    assert timeline.get_timeline(p)['revision']==0


def test_built_generation_preserves_separate_tracks_and_existing_edit(timeline_project,tmp_path):
    client,p,source=timeline_project;script=saved_script(client,p);render=repo.save_render(p,source['path'])
    voice=tmp_path/'voice.wav';music=tmp_path/'music.wav';sf.write(voice,np.ones(24000)*.01,24000);sf.write(music,np.ones(24000)*.02,24000)
    timeline.save_timeline(p,0,Timeline.model_validate({'clips':[{'id':'manual','asset_id':source['id'],'start':0,'end':1}]}))
    generation.capture(p,render['id'],[Clip(source['path'],0,1,mode='blur',scale=1.2)],voice,[{'start':.1,'end':.9,'text':'Texto'}],music,script['id'])
    loaded=generation.prepare(p,render['id'],1)['timeline']
    assert loaded['narration'] and loaded['music'] and loaded['captions'][0]['text']=='Texto'
    assert loaded['clips'][0]['scale']==1.2
    assert loaded['clips'][0]['asset_id']!=loaded['narration']['asset_id']
    assert timeline.get_timeline(p)['timeline']['clips'][0]['id']=='manual'


def test_generated_hold_is_preserved_as_unburned_source_video(timeline_project):
    _,p,source=timeline_project
    doc,notes=generation.build(p,[Clip(source['path'],1.5,2,duration=1)],None,[])
    resource=timeline.asset(p,doc.clips[0].asset_id)
    assert resource['path']!=source['path'] and 'fotograma' in notes
    assert probe_media(resource['path'])['duration']==pytest.approx(1,abs=.04)
    assert doc.clips[0].end==pytest.approx(1,abs=.04)
    timeline.validate(p,doc)
