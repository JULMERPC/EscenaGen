import copy
import subprocess

import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from backend.core import repo
from backend.main import app
from backend.models.assistant import EditBrief, EditPlan, ProposalRequest
from backend.models.timeline import Timeline
from backend.services import edit_assistant as assistant, timeline_service as timeline


@pytest.fixture
def setup_editor(tmp_path):
    with TestClient(app) as client:
        project=client.post('/api/projects',json={'name':'Assistant test','work_title':'Reference'}).json()['id']
        source=tmp_path/'source.mp4'
        subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i','color=navy:s=128x128:d=12:r=30',
                        '-f','lavfi','-i','sine=frequency=440:duration=12','-c:v','libx264','-c:a','aac','-shortest',str(source)],check=True)
        video=timeline.register_asset(project,source,'Test source')
        wav=tmp_path/'voice.wav';sf.write(wav,np.zeros(24000*9),24000)
        voice=timeline.register_asset(project,wav,'Narration','audio')
        doc=Timeline.model_validate({'clips':[{'id':f'c{i}','asset_id':video['id'],'start':i*3,'end':(i+1)*3} for i in range(3)],
                                     'narration':{'asset_id':voice['id']},
                                     'captions':[{'id':'caption','start':0,'end':9,'text':'Existing narration'}]})
        yield client,project,doc,video


def request(doc,**brief):
    return {'revision':0,'timeline':doc.model_dump(),'brief':{'instruction':'Prepare a shorter trailer','target_duration':6,**brief}}


def test_preview_does_not_write_timeline_apply_and_undo_restore_exact_input(setup_editor):
    client,project,doc,_=setup_editor
    url=f'/api/projects/{project}/assistant'
    preview=client.post(f'{url}/proposals',json=request(doc))
    assert preview.status_code==201,preview.text
    plan=preview.json()
    assert plan['provider']=='guided' and plan['summary']['after_duration']==6
    assert timeline.get_timeline(project)['revision']==0
    assert len(doc.clips)==3 and doc.captions[0].end==9
    applied=client.post(f'{url}/proposals/{plan["id"]}/apply',json={'revision':0,'timeline':doc.model_dump()})
    assert applied.status_code==200,applied.text
    saved=applied.json()
    assert saved['revision']==1 and len(saved['timeline']['clips'])==2
    assert saved['timeline']['captions'][0]['end']==6
    assert client.post(f'{url}/proposals/{plan["id"]}/apply',json={'revision':0,'timeline':doc.model_dump()}).status_code==409
    restored=client.post(f'{url}/proposals/{plan["id"]}/undo',json={'revision':1,'timeline':saved['timeline']})
    assert restored.status_code==200
    assert assistant.fingerprint(restored.json()['timeline'])==assistant.fingerprint(doc)
    assert restored.json()['revision']==2
    assert client.get(f'{url}/proposals').json()[0]['status']=='undone'


def test_original_mode_restores_source_sound_and_removes_incompatible_voice_captions(setup_editor):
    client,project,doc,_=setup_editor
    p=client.post(f'/api/projects/{project}/assistant/proposals',json=request(doc,mode='original',target_duration=9)).json()
    assert p['after_payload']['narration'] is None
    assert p['after_payload']['captions']==[]
    assert all(c['source_volume']==1 for c in p['after_payload']['clips'])
    assert doc.narration is not None and doc.captions


def test_stale_local_edits_and_other_window_changes_cannot_be_overwritten(setup_editor):
    client,project,doc,_=setup_editor
    url=f'/api/projects/{project}/assistant'
    proposal=client.post(f'{url}/proposals',json=request(doc)).json()
    changed=doc.model_copy(deep=True);changed.clips.reverse()
    response=client.post(f'{url}/proposals/{proposal["id"]}/apply',json={'revision':0,'timeline':changed.model_dump()})
    assert response.status_code==409
    timeline.save_timeline(project,0,changed)
    response=client.post(f'{url}/proposals/{proposal["id"]}/apply',json={'revision':0,'timeline':doc.model_dump()})
    assert response.status_code==409
    assert timeline.get_timeline(project)['timeline']['clips'][0]['id']=='c2'


def test_undo_refuses_to_erase_new_manual_edits(setup_editor):
    client,project,doc,_=setup_editor
    url=f'/api/projects/{project}/assistant'
    p=client.post(f'{url}/proposals',json=request(doc)).json()
    applied=client.post(f'{url}/proposals/{p["id"]}/apply',json={'revision':0,'timeline':doc.model_dump()}).json()
    changed=Timeline.model_validate(applied['timeline']);changed.clips.reverse()
    timeline.save_timeline(project,1,changed)
    result=client.post(f'{url}/proposals/{p["id"]}/undo',json={'revision':2,'timeline':changed.model_dump()})
    assert result.status_code==409
    assert timeline.get_timeline(project)['revision']==2


def test_discard_and_project_isolation(setup_editor):
    client,project,doc,_=setup_editor
    url=f'/api/projects/{project}/assistant'
    p=client.post(f'{url}/proposals',json=request(doc)).json()
    other=client.post('/api/projects',json={'name':'Other','work_title':'Other'}).json()['id']
    assert client.post(f'/api/projects/{other}/assistant/proposals',json=request(doc)).status_code==422
    assert client.post(f'/api/projects/{other}/assistant/proposals/{p["id"]}/apply',json={'revision':0,'timeline':doc.model_dump()}).status_code==422
    assert client.get(f'/api/projects/{other}/assistant/proposals').json()==[]
    assert client.post(f'{url}/proposals/{p["id"]}/discard').status_code==200
    assert client.post(f'{url}/proposals/{p["id"]}/apply',json={'revision':0,'timeline':doc.model_dump()}).status_code==409
    assert timeline.get_timeline(project)['revision']==0


def test_protected_dialogue_cannot_be_cut_or_dropped(setup_editor):
    client,project,doc,_=setup_editor
    response=client.post(f'/api/projects/{project}/assistant/proposals',json=request(doc,protected_clip_ids=['c2']))
    assert response.status_code==422
    good=client.post(f'/api/projects/{project}/assistant/proposals',json=request(doc,protected_clip_ids=['c0']))
    assert good.status_code==201,good.text
    assert good.json()['after_payload']['clips'][0]['source_volume']==1


@pytest.mark.parametrize('operation',[
    {'type':'run_shell','command':'arbitrary command'},
    {'type':'trim_clip','clip_id':'c0','start':0,'end':99},
    {'type':'trim_clip','clip_id':'c0','start':2,'end':1},
    {'type':'add_effect','effect':{'id':'fx','asset_id':'outside-project','offset':0}},
    {'type':'insert_clip','position':0,'clip':{'id':'x','asset_id':'outside-project','start':0,'end':1}},
])
def test_simulated_model_response_is_validated_before_any_write(setup_editor,operation):
    _,project,doc,_=setup_editor
    class SimulatedModel:
        name='simulated-model'
        def plan(self,brief,snapshot,context):
            assert context['assets'] and 'path' not in context['assets'][0]
            return {'title':'Model response','explanation':'Test structured plan',
                    'operations':[{'type':'clip_audio','clip_id':'c0','volume':.5},operation]}
    with pytest.raises(ValueError):
        assistant.propose(project,ProposalRequest.model_validate(request(doc)),planner=SimulatedModel())
    assert doc.clips[0].source_volume==0
    assert timeline.get_timeline(project)['revision']==0
    with repo.db() as conn:
        assert conn.execute('SELECT count(*) FROM edit_proposals WHERE project_id=?',(project,)).fetchone()[0]==0


def test_model_adapter_can_move_split_and_edit_captions(setup_editor):
    _,project,doc,_=setup_editor
    class ModelAdapter:
        name='simulated-model'
        def plan(self,*args):
            return {'title':'Valid model response','explanation':'Test transaction', 'operations':[
                {'type':'move_clip','clip_id':'c2','position':0},
                {'type':'split_clip','clip_id':'c0','source_time':1.5},
                {'type':'put_caption','caption':{'id':'caption','start':0,'end':2,'text':'Updated'}}]}
    result=assistant.propose(project,ProposalRequest.model_validate(request(doc)),ModelAdapter())
    assert result['after_payload']['clips'][0]['id']=='c2'
    assert len(result['after_payload']['clips'])==4
    assert result['after_payload']['captions'][0]['text']=='Updated'


def test_curiosity_mode_does_not_turn_reference_claims_into_facts(setup_editor,monkeypatch):
    monkeypatch.setattr('backend.api.routes.assistant.availability',lambda:{'provider':'guided','model_connected':False})
    client,project,doc,_=setup_editor
    response=client.post(f'/api/projects/{project}/assistant/proposals',json=request(doc,mode='curiosities')).json()
    assert any('fuentes' in line for line in response['plan']['pending'])
    assert response['after_payload']['narration']==doc.model_dump()['narration']
    capabilities=client.get(f'/api/projects/{project}/assistant/capabilities').json()
    assert not capabilities['model_connected'] and capabilities['provider']=='guided'
    assert 'Hipótesis señalada' in capabilities['modes']['curiosities']['structure']
