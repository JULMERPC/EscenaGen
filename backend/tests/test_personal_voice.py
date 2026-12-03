from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
import io
import json

import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from backend.core.config import settings
from backend.main import app
from backend.models.intelligence import ScriptSegment
from backend.services.subtitles.alignment import align_narration
from backend.services.text_to_speech import qwen_service, tts_service


def test_alignment_keeps_script_words_when_asr_mishears_them():
    segments=[ScriptSegment(id=1,narration='Una amenaza estaba al lado.'),ScriptSegment(id=2,narration='Ahora corre hacia la puerta.')]
    text='Una amenaza estaba salado Ahora corre hacia la puerta'.split()
    transcript={'segments':[{'words':[{'word':w,'start':i*.5,'end':(i+1)*.5} for i,w in enumerate(text)]}]}
    lengths,captions,method=align_narration(segments,transcript,5.0)
    assert method=='word_alignment'
    assert sum(lengths)==pytest.approx(5)
    assert all(length>0 for length in lengths)
    assert ' '.join(c['text'] for c in captions)=='Una amenaza estaba al lado. Ahora corre hacia la puerta.'
    assert all(0<=c['start']<=c['end']<=5 for c in captions)


def test_personal_voice_failure_never_switches_to_windows_voice(monkeypatch):
    def unavailable(*args,**kwargs):
        raise RuntimeError('Qwen no disponible')
    monkeypatch.setattr(qwen_service,'synthesize',unavailable)
    with pytest.raises(RuntimeError,match='Qwen no disponible'):
        tts_service.synthesize('Mi voz',voice='qwen:mi_voz')


def test_qwen_cache_changes_when_reference_text_changes(tmp_path,monkeypatch):
    monkeypatch.setattr(settings,'data_dir',str(tmp_path))
    monkeypatch.setattr(qwen_service,'PROJECT_ROOT',tmp_path)
    python=tmp_path/'.venv-qwen-tts/Scripts/python.exe';python.parent.mkdir(parents=True);python.touch()
    folder=tmp_path/'assets/voices/me';folder.mkdir(parents=True)
    sf.write(folder/'ref.wav',np.zeros(24000),24000)
    metadata={'reference_audio':'ref.wav','reference_text':'Una referencia clara.'}
    (folder/'profile.json').write_text(json.dumps(metadata))
    monkeypatch.setattr(qwen_service,'ensure_service',lambda:None)
    monkeypatch.setattr(qwen_service,'heavy_task',nullcontext)
    calls=[]
    def worker(command,**kwargs):
        request=json.loads(Path(command[2]).read_text())
        calls.append(request)
        sf.write(request['output'],np.zeros(24000),24000)
        Path(command[3]).write_text(json.dumps({'path':request['output']}))
        return SimpleNamespace(returncode=0,stderr='')
    monkeypatch.setattr(qwen_service.subprocess,'run',worker)
    first=qwen_service.synthesize('Hola',voice='qwen:me')
    cached=qwen_service.synthesize('Hola',voice='qwen:me')
    assert first['duration']==1 and not first['cached'] and cached['cached']
    metadata['reference_text']='Otra referencia.'
    (folder/'profile.json').write_text(json.dumps(metadata))
    changed=qwen_service.synthesize('Hola',voice='qwen:me')
    assert changed['path']!=first['path'] and len(calls)==2
    with pytest.raises(ValueError):qwen_service.profile('qwen:../../outside')


def test_voice_selection_and_narration_import(monkeypatch):
    monkeypatch.setattr(qwen_service,'voices',lambda:[{'id':'qwen:me','name':'Mi voz','engine':'qwen3'}])
    with TestClient(app) as client:
        p=client.post('/api/projects',json={'name':'Voice','work_title':'Voice'}).json()
        url=f"/api/projects/{p['id']}"
        response=client.put(f'{url}/voice',json={'voice':'qwen:me'})
        assert response.status_code==200 and response.json()['voice']=='qwen:me'
        assert client.put(f'{url}/voice',json={'voice':'qwen:missing'}).status_code==400
        buffer=io.BytesIO();sf.write(buffer,np.zeros(24000),24000,format='WAV')
        imported=client.post(f'{url}/narration',files={'file':('narration.wav',buffer.getvalue(),'audio/wav')})
        assert imported.status_code==200 and imported.json()['duration']==1
        assert Path(imported.json()['path']).is_file()
        assert client.post(f'{url}/narration',files={'file':('bad.wav',b'not audio','audio/wav')}).status_code==400
        called=[]
        def preview(text,**kwargs):
            called.append(kwargs['voice'])
            return {'path':imported.json()['path'],'duration':1,'voice':kwargs['voice'],'cached':True}
        monkeypatch.setattr(tts_service,'synthesize',preview)
        assert client.post(f'{url}/tts',json={'text':'Mi voz'}).status_code==200
        assert called==['qwen:me']
