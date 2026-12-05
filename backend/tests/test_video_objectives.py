import pytest
from fastapi.testclient import TestClient

from backend.core import repo
from backend.core.db import db,init_db
from backend.models.schemas import ProjectCreate
from backend.core.config import settings
from backend.main import app
from backend.models.intelligence import ScriptDraft,SegmentMatch
from backend.services.script_generation import script_service as script
from backend.services.original_audio_video import generate_original
from backend.services import timeline_service
from backend.services import pipeline
from backend.services.media_probe import probe_media,sha256_file
from backend.tests.test_script_quality import good_draft
from backend.tests.test_timeline import timeline_project
from backend.tests.test_curiosity_quality import curiosity_draft,CONTEXT


def test_project_objective_is_persistent_and_rejects_unknown_modes():
    with TestClient(app) as client:
        p=client.post('/api/projects',json={'name':'Modes','work_title':'Modes'}).json()
        assert p['video_mode']=='narrated'
        url=f"/api/projects/{p['id']}/objective"
        response=client.put(url,json={'video_mode':'curiosities','facts_and_sources':'¿Qué ocurre? Fuente: sinopsis aportada.'})
        assert response.status_code==200
        assert client.get(f"/api/projects/{p['id']}").json()['facts_and_sources'].startswith('¿Qué')
        assert client.put(url,json={'video_mode':'invented'}).status_code==422
        client.put(url,json={'video_mode':'curiosities','facts_and_sources':''})
        assert client.post(f"/api/projects/{p['id']}/script/generate",json={}).status_code==422


@pytest.mark.parametrize('mode,expected',[('narrated','guion promocional'),('original','guion técnico'),('curiosities','explicación narrada')])
def test_selected_objective_changes_the_model_prompt(monkeypatch,mode,expected):
    monkeypatch.setattr(script,'_scene_catalog',lambda *a,**k:'Escena 1: 0–3 s')
    monkeypatch.setattr(script,'_transcript_excerpt',lambda *a:'Un diálogo claro')
    project={'id':'p','work_title':'Obra','synopsis':'Sinopsis','duration_target':30,'style':'horror','spoiler_level':'none',
             'video_mode':mode,'facts_and_sources':'Un hecho aportado y su fuente.'}
    prompt=script.build_prompt(project)
    assert expected in prompt
    if mode=='curiosities':assert 'hipótesis' in prompt and 'Un hecho aportado' in prompt
    if mode=='original':assert 'NO se sintetizará' in prompt


@pytest.mark.parametrize('mode',['original','curiosities'])
def test_non_promotional_scripts_do_not_receive_a_branded_advertising_close(monkeypatch,mode):
    with TestClient(app) as client:
        p=client.post('/api/projects',json={'name':mode,'work_title':'Obra','video_mode':mode,'facts_and_sources':'Pregunta y fuente aportada.'}).json()
        monkeypatch.setattr(script.repo,'list_scenes',lambda *a,**kw:[{'id':'s'}])
        monkeypatch.setattr(script,'_scene_catalog',lambda *a,**kw:'Planos disponibles')
        monkeypatch.setattr(script,'_transcript_excerpt',lambda *a:'Diálogo de referencia')
        monkeypatch.setattr(script.ollama_client,'is_available',lambda:True)
        draft=good_draft();draft.title='Obra'
        if mode=='curiosities':
            repo.set_project_objective(p['id'],mode,CONTEXT)
            draft=curiosity_draft()
        if mode=='original':
            for segment in draft.segments:segment.narration=f'Conservar sonido del plano {segment.id}.'
        calls=[]
        def generate(prompt,**kwargs):
            calls.append(prompt)
            return (draft.model_copy(update={'segments':draft.segments[1:]}) if mode=='curiosities' else draft).model_dump_json()
        monkeypatch.setattr(script.ollama_client,'generate_json',generate)
        result=script.generate_script(p['id'])
        assert len(result['payload']['segments'])==5
        assert result['payload']['meta']['video_mode']==mode
        assert len(calls)==1


def test_original_mode_exports_source_audio_without_synthesizing_voice(timeline_project,monkeypatch):
    client,project,source=timeline_project
    media=repo.add_media(project,source['path'],'Original.mp4',sha256_file(source['path']),probe_media(source['path']))
    repo.replace_scenes(project,media['id'],[{'index':1,'start':0,'end':.6,'duration':.6},{'index':2,'start':.6,'end':1.5,'duration':.9}])
    scenes=repo.list_scenes(project)
    draft=ScriptDraft(title='Montaje',hook='Impacto',segments=[{'id':1,'narration':'Nota técnica','target_duration':1.2}])
    matches=[SegmentMatch(segment_id=1,narration='Nota técnica',candidates=[{**s,'scene_id':s['id'],'score':1} for s in scenes])]
    monkeypatch.setattr(settings,'render_width',160);monkeypatch.setattr(settings,'render_height',240)
    result=generate_original(project,draft,matches)
    assert result['voice'] is None and result['alignment']=='source_audio'
    saved=timeline_service.get_timeline(project)['timeline']
    assert saved['narration'] is None and saved['captions']==[]
    assert saved['clips'][0]['end']==.6 and saved['clips'][1]['start']==.6
    assert sum(c['end']-c['start'] for c in saved['clips'])==pytest.approx(1.2)
    assert all(c['source_volume']==1 for c in saved['clips'])


def test_full_original_pipeline_does_not_call_tts(timeline_project,monkeypatch):
    client,project,source=timeline_project
    client.put(f'/api/projects/{project}/objective',json={'video_mode':'original','facts_and_sources':''})
    media=repo.add_media(project,source['path'],'Original.mp4',sha256_file(source['path']),probe_media(source['path']))
    repo.replace_scenes(project,media['id'],[{'index':1,'start':0,'end':.7,'duration':.7}])
    scene=repo.list_scenes(project)[0]
    repo.upsert_transcript(project,media['id'],{'language':'es','language_probability':1,'duration':2,'segments':[]})
    draft=client.put(f'/api/projects/{project}/script',json={'title':'Original','hook':'Inicio','segments':[{'id':1,'narration':'Conservar el sonido original','target_duration':1}],
                                                        'selections':{'1':scene['id']}}).json()
    monkeypatch.setattr(settings,'render_width',160);monkeypatch.setattr(settings,'render_height',240)
    def forbidden(*args,**kwargs):raise AssertionError('Original mode must not synthesize narration')
    monkeypatch.setattr(pipeline.tts_service,'synthesize',forbidden)
    result=pipeline.generate_video(project,script_id=draft['id'])
    assert result['video_mode']=='original' and result['voice'] is None
    assert result['duration']==pytest.approx(.7,abs=.05)


def test_legacy_applied_objective_moves_to_script_settings_only_once(tmp_path,monkeypatch):
    monkeypatch.setattr(settings,'data_dir',str(tmp_path));init_db()
    p=repo.create_project(ProjectCreate(name='Legacy',work_title='Legacy').model_dump())
    import json
    with db() as c:
        c.execute('INSERT INTO edit_proposals VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',('old',p['id'],0,1,'applied','guided',json.dumps({'mode':'curiosities','facts_and_sources':'Fuentes anteriores'}),'{}','{}','{}','{}',repo.now()))
        c.execute('ALTER TABLE projects DROP COLUMN video_mode')
        c.execute('ALTER TABLE projects DROP COLUMN facts_and_sources')
    init_db()
    assert repo.get_project(p['id'])['video_mode']=='curiosities'
    assert repo.get_project(p['id'])['facts_and_sources']=='Fuentes anteriores'
    repo.set_project_objective(p['id'],'original','Nueva elección');init_db()
    assert repo.get_project(p['id'])['video_mode']=='original'
