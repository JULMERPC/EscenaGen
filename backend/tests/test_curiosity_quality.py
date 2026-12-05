import pytest
from fastapi.testclient import TestClient

from backend.core import repo
from backend.main import app
from backend.models.intelligence import ScriptDraft
from backend.services.script_generation import script_service as service
from backend.services.script_generation.curiosity import primary_question, validate_curiosity_narration

QUESTION='¿Puede el corazón de un guerrero vencer a un gigante cuando todo parece perdido?'
CONTEXT=f'''Pregunta principal:\n{QUESTION}
Hechos confirmados: El protagonista enfrenta un desafío superior a sus fuerzas y tamaño.
Decide actuar pese al miedo. La premisa destaca valentía, sacrificio y determinación.
Fuente: premisa aportada por el usuario, sin revelar el desenlace.
Hipótesis a explorar: ¿Qué pasaría si su verdadera fuerza fuera su voluntad de no rendirse?'''


def curiosity_draft():
    lines=[QUESTION,
           'Según los hechos aportados, el protagonista afronta un desafío superior a sus fuerzas y decide actuar pese al miedo.',
           'La premisa destaca valentía, sacrificio y determinación: eso permite explorar su decisión, pero no demuestra cómo termina el enfrentamiento.',
           'Como hipótesis, su voluntad podría importar más que el tamaño; sería una interpretación temática, no un desenlace confirmado.',
           'Por eso, la respuesta provisional apunta a su determinación: los hechos disponibles muestran que actúa, sin asegurar que vence al gigante.']
    return ScriptDraft(title='Obra',hook=QUESTION,segments=[{'id':i+1,'narration':line,'visual_query_en':'a small warrior facing a towering opponent','target_duration':6} for i,line in enumerate(lines)])


def project_context():
    return {'id':'test','work_title':'Obra','synopsis':'Premisa','style':'cinematic','spoiler_level':'none','duration_target':30,'video_mode':'curiosities','facts_and_sources':CONTEXT}


def test_question_must_be_narrated_not_only_stored_in_hook():
    draft=curiosity_draft();draft.segments[0].narration='Muy bien, escuchen, hagamos lo que vinimos a hacer. El Tio Jake pendra. Creo que estaba en una misión.'
    with pytest.raises(ValueError,match='primer segmento'):
        service.validate_generated_script(draft,project_context())


@pytest.mark.parametrize('question',['¿Por qué Jake necesita pasar el verano con su equipo?', '¿Cómo construyeron esta nave espacial?'])
def test_unrelated_narrated_question_is_rejected(question):
    draft=curiosity_draft();draft.segments[0].narration=question
    with pytest.raises(ValueError,match='pregunta principal'):
        validate_curiosity_narration(draft,project_context())


def test_copying_unrelated_dialogue_after_the_question_is_rejected():
    draft=curiosity_draft()
    for segment in draft.segments[1:]:
        segment.narration='Estamos. Está un poco herido, así que creo que será divertido que se queden el verano.'
    with pytest.raises(ValueError,match='desarrollar los hechos'):
        validate_curiosity_narration(draft,project_context())


def test_explicitly_invented_character_name_is_rejected():
    draft=curiosity_draft();draft.segments[1].narration+=' El protagonista es un joven llamado Juanito.'
    with pytest.raises(ValueError,match='No inventes nombres'):
        validate_curiosity_narration(draft,project_context())


def test_mixed_language_generation_artifacts_are_rejected():
    draft=curiosity_draft();draft.segments[1].narration+=' Decide dar un步向ante.'
    with pytest.raises(ValueError,match='español'):
        validate_curiosity_narration(draft,project_context())


@pytest.mark.parametrize('problem',['repeated_question','unsupported_ending'])
def test_rhetorical_loops_and_an_invented_definitive_answer_are_rejected(problem):
    draft=curiosity_draft()
    if problem=='repeated_question':
        for i,s in enumerate(draft.segments[1:]):s.narration+= ' ¿Qué haría usted en su lugar?' if i%2 else ' ¿Qué haría en su lugar?'
    else:draft.segments[-1].narration='El guerrero logra vencer al gigante y demuestra que puede superar cualquier adversidad.'
    with pytest.raises(ValueError,match='pregunta retórica|respuesta provisional'):
        validate_curiosity_narration(draft,project_context())


def test_qwen3_script_requests_disable_thinking(monkeypatch):
    from types import SimpleNamespace
    from backend.services.script_generation import ollama_client
    calls=[]
    def post(url,**kwargs):calls.append(kwargs['json']);return SimpleNamespace(status_code=200,json=lambda:{'response':'{}'})
    monkeypatch.setattr(ollama_client.httpx,'post',post)
    ollama_client.generate_json('Context',model='qwen3.5:4b-q4_K_M')
    assert calls[0]['think'] is False


def test_hypothesis_is_marked_in_the_spoken_text_and_source_question_is_extracted():
    assert primary_question(CONTEXT)==QUESTION
    assert primary_question('Pregunta principal: Puede ganar el guerrero?')=='Puede ganar el guerrero?'
    draft=curiosity_draft();service.validate_generated_script(draft,project_context())
    draft.segments[3].narration=draft.segments[3].narration.replace('Como hipótesis,','Sin ninguna duda,')
    with pytest.raises(ValueError,match='hipótesis'):
        validate_curiosity_narration(draft,project_context())


def test_curiosity_prompt_excludes_transcript_even_when_its_language_is_confident(monkeypatch):
    calls=[]
    def scenes(pid,**kwargs):calls.append(kwargs);return 'Escenas sin diálogo'
    def forbidden(*args):raise AssertionError('The transcript must not displace the user context')
    monkeypatch.setattr(service,'_scene_catalog',scenes)
    monkeypatch.setattr(service,'_transcript_excerpt',forbidden)
    prompt=service.build_prompt(project_context())
    assert calls==[{'limit':12,'include_dialogue':False}]
    assert QUESTION in prompt and 'primer segmento' in prompt and 'hipótesis' in prompt


def test_invalid_curiosity_attempt_is_retried_before_saving_and_question_length_is_flexible(monkeypatch):
    with TestClient(app) as client:
        p=client.post('/api/projects',json={'name':'Curiosity','work_title':'Obra','video_mode':'curiosities','facts_and_sources':CONTEXT}).json()
        monkeypatch.setattr(service.ollama_client,'is_available',lambda:True)
        calls=[]
        def generate(prompt,**options):
            calls.append(prompt)
            assert options['model']==service.settings.curiosity_model
            assert options['schema']['properties']['segments']['minItems']==4
            draft=curiosity_draft()
            if len(calls)==1:
                for segment in draft.segments[1:]:segment.narration='Un equipo se reúne para pasar juntos el verano.'
            else:
                assert repo.get_latest_script(p['id']) is None
                assert 'desarrollar los hechos' in prompt
            return draft.model_copy(update={'segments':draft.segments[1:]}).model_dump_json()
        monkeypatch.setattr(service.ollama_client,'generate_json',generate)
        saved=service.generate_script(p['id'])
        assert len(calls)==2
        assert saved['payload']['segments'][0]['narration']==QUESTION
        assert saved['payload']['meta']['video_mode']=='curiosities'
        assert len(saved['payload']['segments'])==5


def test_manual_save_preview_and_render_reject_legacy_bad_script_without_relabeling_it(monkeypatch):
    with TestClient(app) as client:
        p=client.post('/api/projects',json={'name':'Legacy question','work_title':'Obra'}).json();base=f"/api/projects/{p['id']}"
        bad=curiosity_draft();bad.segments[0].narration='Un equipo se reúne para pasar juntos el verano.'
        previous=client.put(base+'/script',json=bad.model_dump()).json()
        client.put(base+'/objective',json={'video_mode':'curiosities','facts_and_sources':CONTEXT})
        assert client.post(base+'/script/validate',json=bad.model_dump()).status_code==422
        assert client.put(base+'/script',json=bad.model_dump()).status_code==422
        def forbidden(*args,**kwargs):raise AssertionError('No expensive job should be queued')
        from backend.api.routes import pipeline
        monkeypatch.setattr(pipeline.runner,'submit',forbidden)
        assert client.post(base+'/generate',json={'script_id':previous['id']}).status_code==422
        still_saved=client.get(base+'/script').json()
        assert still_saved['payload']==previous['payload']
        good=curiosity_draft()
        assert client.post(base+'/script/validate',json=good.model_dump()).json()=={'valid':True}
        assert client.put(base+'/script',json=good.model_dump()).status_code==200
