import pytest
from fastapi.testclient import TestClient

from backend.core.config import settings
from backend.core.db import db, init_db
from backend.main import app
from backend.services.text_to_speech import qwen_service, tts_service


def test_catalogue_lists_only_configured_qwen_profiles(monkeypatch):
    monkeypatch.setattr(qwen_service,'voices',lambda:[{'id':'qwen:me','name':'Mi voz','engine':'qwen3'}])
    monkeypatch.setattr(qwen_service,'available',lambda:True)
    with TestClient(app) as client:
        data=client.get('/api/voices').json()
        assert data=={'voices':[{'id':'qwen:me','name':'Mi voz','engine':'qwen3'}],'qwen_online':True}
        p=client.post('/api/projects',json={'name':'Default voice','work_title':'Voice'}).json()
        assert p['voice']==settings.tts_voice
        assert client.put(f"/api/projects/{p['id']}/voice",json={'voice':'ef_dora'}).status_code==400


def test_old_projects_upgrade_idempotently_without_changing_project_metadata():
    with TestClient(app) as client:
        p=client.post('/api/projects',json={'name':'Old project','work_title':'Voice'}).json()
        with db() as conn:
            conn.execute("UPDATE projects SET voice='ef_dora' WHERE id=?",(p['id'],))
        init_db();init_db()
        updated=client.get(f"/api/projects/{p['id']}").json()
        assert updated['voice']==settings.tts_voice
        assert updated['name']==p['name'] and updated['updated_at']==p['updated_at']


def test_default_synthesis_uses_qwen_and_retired_voices_are_rejected(monkeypatch):
    calls=[]
    monkeypatch.setattr(qwen_service,'synthesize',lambda text,**kw:calls.append(kw) or {'engine':'qwen3'})
    assert tts_service.synthesize('Texto')['engine']=='qwen3'
    assert calls==[{'voice':settings.tts_voice,'speed':settings.tts_speed}]
    with pytest.raises(ValueError,match='Qwen3-TTS'):
        tts_service.synthesize('Texto',voice='ef_dora')
    assert len(calls)==1


def test_new_project_and_preview_reject_retired_voice():
    with TestClient(app) as client:
        assert client.post('/api/projects',json={'name':'Old voice','work_title':'Voice','voice':'ef_dora'}).status_code==422
        p=client.post('/api/projects',json={'name':'Voice','work_title':'Voice'}).json()
        result=client.post(f"/api/projects/{p['id']}/tts",json={'text':'Hola','voice':'ef_dora'})
        assert result.status_code==422 and 'Qwen3-TTS' in result.text
