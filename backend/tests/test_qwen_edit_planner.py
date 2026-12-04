import json
import time

import httpx
import pytest

from backend.models.assistant import ProposalRequest
from backend.services import edit_assistant as assistant, qwen_edit_planner as qwen
from backend.services import timeline_service as timeline
from backend.tests.test_edit_assistant import setup_editor, request


def response(plan, status=200):
    return httpx.Response(status, json={'message':{'content':json.dumps(plan)},'done_reason':'stop'},
                          request=httpx.Request('POST','http://localhost/api/chat'))


def plan(operations):
    return {'title':'Montaje propuesto','explanation':'Mover el último plano al inicio.', 'operations':operations}


def test_qwen_payload_and_real_validation_keep_preview_read_only(setup_editor, monkeypatch):
    _,project,doc,_ = setup_editor
    calls = []
    def post(url, **kwargs):
        calls.append(kwargs['json'])
        return response(plan([{'type':'move_clip','clip_id':'C3','position':0}]))
    monkeypatch.setattr(qwen.httpx,'post',post)
    result = assistant.propose(project,ProposalRequest.model_validate({**request(doc),'provider':'qwen'}))
    assert result['provider'].startswith('qwen:')
    assert result['after_payload']['clips'][0]['id']=='c2'
    assert timeline.get_timeline(project)['revision']==0
    payload = calls[0]
    assert payload['think'] is False and payload['stream'] is False and payload['keep_alive']==0
    assert payload['format']['$defs']['TrimCut']['additionalProperties'] is False
    assert payload['format']['$defs']['TrimCut']['properties']['clip_id']['enum']==['C1','C2','C3']
    assert 'images' not in payload['messages'][1]
    encoded = json.loads(payload['messages'][1]['content'].split('\nFotogramas')[0])
    assert encoded['timeline']['clips'][0]['id']=='C1'
    assert encoded['timeline']['clips'][0]['asset_id']=='A1'
    assert any('Sin análisis visual' in p for p in result['plan']['pending'])


def test_invalid_model_response_gets_one_repair_before_persisting(setup_editor, monkeypatch):
    _,project,doc,_ = setup_editor
    calls=[]
    def post(url,**kwargs):
        calls.append(kwargs['json'])
        return response(plan([{'type':'trim_clip','clip_id':'c0','start':0,'end':99}]) if len(calls)==1
                        else plan([{'type':'move_clip','clip_id':'c2','position':0}]))
    monkeypatch.setattr(qwen.httpx,'post',post)
    result=assistant.propose(project,ProposalRequest.model_validate({**request(doc),'provider':'qwen'}))
    assert len(calls)==2 and 'Error de validación' in calls[1]['messages'][-1]['content']
    assert result['after_payload']['clips'][0]['id']=='c2'


def test_protected_dialogue_rejects_both_attempts_and_leaves_no_proposal(setup_editor, monkeypatch):
    _,project,doc,_ = setup_editor
    monkeypatch.setattr(qwen.httpx,'post',lambda *a,**kw:response(plan([{'type':'remove_clip','clip_id':'c2'}])))
    with pytest.raises(ValueError,match='segundo intento'):
        assistant.propose(project,ProposalRequest.model_validate({**request(doc,protected_clip_ids=['c2']),'provider':'qwen'}))
    with assistant.db() as conn:
        assert conn.execute('SELECT count(*) FROM edit_proposals WHERE project_id=?',(project,)).fetchone()[0]==0
    assert timeline.get_timeline(project)['revision']==0


def test_optional_visual_samples_come_only_from_registered_media(setup_editor,monkeypatch):
    _,project,doc,_=setup_editor
    calls=[]
    def post(url,**kwargs):
        calls.append(kwargs['json'])
        return response(plan([]))
    monkeypatch.setattr(qwen.httpx,'post',post)
    result=assistant.propose(project,ProposalRequest.model_validate({**request(doc),'provider':'qwen','visual_analysis':True}))
    assert result['summary']['visual_frames']==3
    assert len(calls[0]['messages'][1]['images'])==3
    assert 'source_time' in calls[0]['messages'][1]['content']


def test_missing_model_does_not_start_job_or_download(setup_editor,monkeypatch):
    client,project,doc,_=setup_editor
    monkeypatch.setattr('backend.api.routes.assistant.availability',lambda:{'model_connected':False,'message':'Falta instalar Qwen'})
    r=client.post(f'/api/projects/{project}/assistant/proposals',json={**request(doc),'provider':'qwen'})
    assert r.status_code==409 and 'Falta instalar' in r.text
    assert timeline.get_timeline(project)['revision']==0


def test_async_qwen_job_can_be_reviewed_applied_and_undone(setup_editor,monkeypatch):
    client,project,doc,_=setup_editor
    monkeypatch.setattr('backend.api.routes.assistant.availability',lambda:{'model_connected':True})
    monkeypatch.setattr(qwen.httpx,'post',lambda *a,**kw:response(plan([{'type':'move_clip','clip_id':'c2','position':0}])))
    url=f'/api/projects/{project}/assistant/proposals'
    r=client.post(url,json={**request(doc),'provider':'qwen'})
    assert r.status_code==202,r.text
    for _ in range(100):
        job=client.get('/api/jobs/'+r.json()['job_id']).json()
        if job['status'] in ('done','error'):
            break
        time.sleep(.02)
    assert job['status']=='done',job
    p=job['result']
    applied=client.post(f'{url}/{p["id"]}/apply',json={'revision':0,'timeline':doc.model_dump()})
    assert applied.status_code==200,applied.text
    restored=client.post(f'{url}/{p["id"]}/undo',json={'revision':1,'timeline':applied.json()['timeline']})
    assert restored.status_code==200,restored.text
    assert assistant.fingerprint(restored.json()['timeline'])==assistant.fingerprint(doc)


def test_ollama_unavailable_gives_actionable_error(setup_editor,monkeypatch):
    _,project,doc,_=setup_editor
    def fail(*args,**kwargs):
        raise httpx.ConnectError('unavailable')
    monkeypatch.setattr(qwen.httpx,'post',fail)
    with pytest.raises(ValueError,match='Ollama esté activo'):
        qwen.QwenPlanner(project).plan(ProposalRequest.model_validate(request(doc)).brief,doc,assistant.build_context(project))


def test_availability_checks_exact_installed_model_without_pulling(monkeypatch):
    monkeypatch.setattr(qwen.httpx,'get',lambda *a,**kw:httpx.Response(200,json={'models':[{'name':qwen.settings.assistant_model}]},request=httpx.Request('GET','http://localhost/api/tags')))
    assert qwen.availability()['model_connected']


def test_aliases_decode_only_ids_and_preserve_text_and_unknown_references():
    maps=[{'C1':'real-cut'},{'A1':'real-asset'},{'T1':'real-caption'},{'E1':'real-effect'}]
    raw=plan([{'type':'trim_clip','clip_id':'C1','start':0,'end':2},
              {'type':'put_caption','caption':{'id':'T1','text':'C1 y A1 son texto','start':0,'end':2}},
              {'type':'insert_clip','position':0,'clip':{'id':'new','asset_id':'A1','start':0,'end':2}},
              {'type':'remove_clip','clip_id':'UNKNOWN'}])
    decoded=qwen.decode_plan(raw,maps)
    assert decoded['operations'][0]['clip_id']=='real-cut'
    assert decoded['operations'][1]['caption']['id']=='real-caption'
    assert decoded['operations'][1]['caption']['text']=='C1 y A1 son texto'
    assert decoded['operations'][2]['clip']['asset_id']=='real-asset'
    assert decoded['operations'][3]['clip_id']=='UNKNOWN'
    assert raw['operations'][0]['clip_id']=='C1'


def test_model_cannot_save_current_proposal_after_another_window_saves(setup_editor,monkeypatch):
    _,project,doc,_=setup_editor
    def post(*args,**kwargs):
        timeline.save_timeline(project,0,doc)
        return response(plan([]))
    monkeypatch.setattr(qwen.httpx,'post',post)
    with pytest.raises(timeline.RevisionConflict,match='mientras Qwen'):
        assistant.propose(project,ProposalRequest.model_validate({**request(doc),'provider':'qwen'}))
    with assistant.db() as conn:
        assert conn.execute('SELECT count(*) FROM edit_proposals WHERE project_id=?',(project,)).fetchone()[0]==0


@pytest.mark.parametrize('mode',['narrated','original'])
def test_form_audio_constraints_are_visible_operations_even_when_model_omits_them(setup_editor,monkeypatch,mode):
    _,project,doc,_=setup_editor
    calls=[]
    def post(*args,**kwargs):
        calls.append(kwargs['json'])
        return response(plan([{'type':'move_clip','clip_id':'C3','position':0}]))
    monkeypatch.setattr(qwen.httpx,'post',post)
    result=assistant.propose(project,ProposalRequest.model_validate({**request(doc,mode=mode,target_duration=9,protected_clip_ids=['c0','c1']),'provider':'qwen'}))
    assert len(calls)==1
    assert all(c['source_volume']==1 for c in result['after_payload']['clips'] if c['id'] in ('c0','c1'))
    if mode=='original':
        assert result['after_payload']['narration'] is None
        assert result['plan']['operations'][-1]['type']=='use_original_audio'
        context=json.loads(calls[0]['messages'][1]['content'].split('\nFotogramas')[0])
        assert context['timeline']['narration'] is None and context['timeline']['captions']==[]
    else:
        assert result['after_payload']['narration'] is not None
        assert all(op['type']=='clip_audio' for op in result['plan']['operations'][-2:])


def test_final_duration_constraint_cannot_delete_a_clip_before_its_move(setup_editor,monkeypatch):
    _,project,doc,_=setup_editor
    monkeypatch.setattr(qwen.httpx,'post',lambda *a,**kw:response(plan([
        {'type':'trim_sequence','duration':6},{'type':'move_clip','clip_id':'C3','position':0}])))
    result=assistant.propose(project,ProposalRequest.model_validate({**request(doc,mode='original',protected_clip_ids=['c2']),'provider':'qwen'}))
    assert [c['id'] for c in result['after_payload']['clips']]==['c2','c0']
    assert result['summary']['after_duration']==6
    assert result['plan']['operations'][0]['type']=='move_clip'
