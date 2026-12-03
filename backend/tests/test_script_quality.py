import json

import pytest
from fastapi.testclient import TestClient

from backend.core import repo
from backend.main import app
from backend.models.intelligence import ScriptDraft
from backend.services.script_generation import script_service as service


def good_draft():
    return ScriptDraft(title="La noche", hook="¿Entrarías?", segments=[
        {"id":i, "narration":f"Imagina una noche donde cada sombra esconde un peligro y cada puerta cerrada parece una nueva trampa número {i}.",
         "visual_query_en":"a dark corridor", "target_duration":6} for i in range(1,6)
    ])


def test_short_and_unfounded_scripts_are_rejected():
    project={"duration_target":30,"synopsis":"Una noche de terror."}
    short=ScriptDraft(title="T",hook="H",segments=[{"id":1,"narration":"Una vez.","target_duration":5}])
    with pytest.raises(ValueError,match="segmentos"):
        service.validate_generated_script(short,project)
    draft=good_draft()
    draft.cta="Mírala en Netflix."
    with pytest.raises(ValueError,match="plataforma"):
        service.validate_generated_script(draft,project)


def test_rejected_attempt_is_not_saved_and_is_regenerated(monkeypatch):
    with TestClient(app) as client:
        project=client.post('/api/projects',json={"name":"Quality","work_title":"Quality","synopsis":"Una noche de terror."}).json()
        calls=[]
        def generate(prompt,**options):
            calls.append(prompt)
            assert options['schema']['properties']['segments']['minItems']==5
            if len(calls)==1:
                return json.dumps({"title":"T","hook":"H","segments":[]})
            assert repo.get_latest_script(project['id']) is None
            return good_draft().model_dump_json()
        monkeypatch.setattr(service.ollama_client,'is_available',lambda:True)
        monkeypatch.setattr(service.ollama_client,'generate_json',generate)
        saved=service.generate_script(project['id'])
        assert len(calls)==2
        assert len(saved['payload']['segments'])==6
        assert saved['payload']['meta']['planned_duration']>=30
        assert project['work_title'] in saved['payload']['segments'][-1]['narration']


def test_repeated_hook_is_rejected_even_with_unique_segments():
    draft=good_draft()
    for i,segment in enumerate(draft.segments,1):
        segment.narration=f"En el pasillo {i} se escuchan pasos y nadie sabe qué peligro se acerca. ¿Quién sigue ahí?"
    with pytest.raises(ValueError,match="repeticiones"):
        service.validate_generated_script(draft,{"duration_target":30,"synopsis":"Terror nocturno."})


def test_branded_closing_does_not_duplicate_on_reuse():
    draft=good_draft()
    project={"work_title":"Resident Evil: Noche Cero"}
    service.ensure_branded_closing(draft,project)
    service.ensure_branded_closing(draft,project)
    assert len(draft.segments)==6
    assert project['work_title'] in draft.cta


def test_uncertain_language_is_not_used_as_factual_context(monkeypatch):
    monkeypatch.setattr(service.repo,'list_media',lambda pid:[{'id':'low'},{'id':'clear'}])
    def transcript(mid):
        return {'language_probability':.2 if mid=='low' else .9,
                'segments':[{'start':0,'end':1,'text':'ruido ambiguo' if mid=='low' else 'un diálogo claro'}]}
    monkeypatch.setattr(service.repo,'get_transcript',transcript)
    context=service._transcript_excerpt('test')
    assert 'ruido ambiguo' not in context
    assert 'un diálogo claro' in context
