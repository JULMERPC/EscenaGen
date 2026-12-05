import json
import threading
import time
from types import SimpleNamespace
import numpy as np
import pytest
import soundfile as sf
from backend.core import repo
from backend.core.jobs import JobRunner,remember_script
from backend.models.timeline import Timeline
from backend.models.intelligence import ScriptSegment
from backend.services import timeline_service as timeline
from backend.services.audio_mix import duck_gain
from backend.services.subtitles.generator import group_words
from backend.services.subtitles.alignment import align_narration
from backend.tests.test_timeline import timeline_project


def wait_job(runner,job):
    deadline=time.monotonic()+8
    while time.monotonic()<deadline:
        data=runner.get(job)
        if data['status'] in ('done','error','cancelled'):return data
        time.sleep(.02)
    raise AssertionError('Job did not finish')


def test_caption_questions_and_pauses_do_not_merge_sentences():
    words=[{'word':w,'start':a,'end':b} for w,a,b in [('¿Puede',0,.2),('ganar?',.2,.4),('El',.4,.6),('héroe',1.2,1.5)]]
    assert [c['text'] for c in group_words(words,max_chars=100)]==['¿Puede ganar?','El','héroe']
    segments=[ScriptSegment(id=1,narration='Primera frase'),ScriptSegment(id=2,narration='Segunda frase')]
    transcript={'segments':[{'words':[{'word':w,'start':i*.3,'end':(i+1)*.3} for i,w in enumerate('Primera frase Segunda frase'.split())]}]}
    _,captions,method=align_narration(segments,transcript,1.2)
    assert [c['text'] for c in captions]==['Primera frase','Segunda frase'] and method=='word_alignment'


def test_instantaneous_whisper_word_keeps_the_question_and_valid_caption_times():
    segment=ScriptSegment(id=1,narration='¿Puede ganar? Sí.')
    transcript={'segments':[{'words':[{'word':w,'start':a,'end':b} for w,a,b in [('Puede',0,.3),('ganar',.3,.6),('Sí',.6,.6)]]}]}
    _,captions,method=align_narration([segment],transcript,.6)
    assert method=='word_alignment' and all(c['end']>c['start'] for c in captions)
    assert [c['text'] for c in captions]==['¿Puede ganar?','Sí.']


def test_duck_envelope_attack_and_release():
    ranges=[(1,2)]
    assert duck_gain(.8,ranges,.3)==1
    assert duck_gain(.96,ranges,.3)==pytest.approx(.65)
    assert duck_gain(1.5,ranges,.3)==.3
    assert duck_gain(2.14,ranges,.3)==pytest.approx(.65)
    assert duck_gain(2.4,ranges,.3)==1


def test_music_duck_is_audible_and_horizontal_render_has_matching_ass(timeline_project,tmp_path,monkeypatch):
    from backend.core.config import settings
    client,p,video=timeline_project
    rate=24000;t=np.arange(rate)/rate
    voice=tmp_path/'voice.wav';music=tmp_path/'music.wav';sf.write(voice,np.sin(2*np.pi*1000*t)*.05,rate);sf.write(music,np.sin(2*np.pi*100*t)*.1,rate)
    v=timeline.register_asset(p,voice,'voice','audio');m=timeline.register_asset(p,music,'music','audio')
    document=Timeline.model_validate({'output_format':'horizontal','duck_music':True,'duck_level':.2,
      'clips':[{'id':'a','asset_id':video['id'],'start':0,'end':1.5},{'id':'b','asset_id':video['id'],'start':0,'end':1.5}],
      'narration':{'asset_id':v['id'],'offset':1,'duration':1,'fade_out':0},'music':{'asset_id':m['id'],'volume':1,'fade_out':0},'captions':[{'id':'text','start':1,'end':2,'text':'Voz'}]})
    mixed=tmp_path/'mixed.wav';timeline._mix_audio(p,document,mixed,3);samples,sr=sf.read(mixed)
    def amplitude(a,b):
        values=samples[int(a*sr):int(b*sr),0];clock=np.arange(len(values))/sr
        return abs(np.dot(values,np.exp(-2j*np.pi*100*clock)))*2/len(values)
    assert amplitude(1.2,1.6)<amplitude(.2,.6)*.3
    assert amplitude(2.5,2.9)>amplitude(1.2,1.6)*3
    monkeypatch.setattr(settings,'render_width',160);monkeypatch.setattr(settings,'render_height',240)
    result=timeline.export_timeline(p,{'revision':0,'timeline':document.model_dump()})
    assert (result['width'],result['height'])==(240,160)
    from pathlib import Path
    ass=next((settings.root/'projects'/p/'timeline-exports').glob('*/captions.ass')).read_text(encoding='utf-8')
    assert 'PlayResX: 240' in ass and 'PlayResY: 160' in ass
    response=client.post(f'/api/projects/{p}/timeline/balance-voice',json=document.model_dump())
    assert response.status_code==200 and 0<response.json()['volume']<=2


def test_cancel_queued_and_running_then_retry_without_killing_processes():
    from backend.core.db import init_db
    init_db();runner=JobRunner(1);started=threading.Event();release=threading.Event();seen=[]
    def task(progress=None):
        started.set();release.wait(3);progress('Next stage',.5);seen.append('ran');return 1
    first=runner.submit('test',task);assert started.wait(3)
    second=runner.submit('test',lambda:seen.append('queued'))
    runner.cancel(second);assert runner.get(second)['status']=='cancelled'
    runner.cancel(first);release.set();assert wait_job(runner,first)['status']=='cancelled';assert not seen
    new=runner.retry(first);assert wait_job(runner,new)['status']=='done' and seen==['ran']
    runner._pool.shutdown()


def test_retry_after_restart_reuses_script_checkpoint(monkeypatch):
    from backend.core.db import init_db
    from backend.services import pipeline
    init_db();one=JobRunner(1)
    def generate_video(project,script_id=None):
        if not script_id:remember_script('already-generated');raise ValueError('Voice failed')
        return {'script_id':script_id}
    generate_video.__module__='backend.services.pipeline'
    monkeypatch.setattr(pipeline,'generate_video',generate_video)
    job=one.submit('generate_video',generate_video,'p');assert wait_job(one,job)['status']=='error';one._pool.shutdown()
    two=JobRunner(1);new=two.retry(job);assert wait_job(two,new)['result']['script_id']=='already-generated';two._pool.shutdown()


def test_scene_description_requires_review_and_protects_edits(timeline_project,monkeypatch):
    from backend.services import scene_description as service
    from backend.services.media_probe import probe_media,sha256_file
    client,p,source=timeline_project
    media=repo.add_media(p,source['path'],'Scene',sha256_file(source['path']),probe_media(source['path']))
    repo.replace_scenes(p,media['id'],[{'index':0,'start':0,'end':1,'duration':1}]);scene=repo.list_scenes(p)[0];calls=[]
    def post(*args,**kwargs):
        calls.append(kwargs['json']);return SimpleNamespace(raise_for_status=lambda:None,json=lambda:{'message':{'content':json.dumps({'description':'Se observa una pantalla roja, sin personajes visibles.','visual_query_en':'a red screen'})}})
    monkeypatch.setattr(service.httpx,'post',post)
    service.describe(p,scene['id']);current=service.read(p,scene['id']);assert not current['description_reviewed'] and len(calls[0]['messages'][1]['images'])==3
    url=f"/api/projects/{p}/scenes/{scene['id']}/description"
    body={'description':'Pantalla roja sin personas','visual_query_en':'a red screen','revision':current['description_revision']}
    assert client.put(url,json=body).json()['description_reviewed']==1
    assert client.put(url,json=body).status_code==409
    service.describe(p,scene['id']);assert len(calls)==1
    assert client.get(f"/api/projects/other/scenes/{scene['id']}/description").status_code==404


def test_reviewed_description_enters_candidates_even_when_clip_did_not_select_it(monkeypatch):
    from backend.services.clip_matching import matcher
    from backend.models.intelligence import ScriptDraft
    rows=[{'scene_id':sid,'id':sid,'project_id':'p','media_id':'m','idx':i,'start_time':i,'end_time':i+1,'duration':1,'score':.3,
           'visual_description':'Guerrero rescata niño' if i else '', 'description_query_en':'warrior saves child','description_reviewed':int(i==1)} for i,sid in enumerate(('a','b'))]
    monkeypatch.setattr(matcher.repo,'list_scenes',lambda *a,**k:rows)
    monkeypatch.setattr(matcher.repo,'list_media',lambda *a:[{'id':'m'}])
    monkeypatch.setattr(matcher.repo,'get_transcript',lambda *a:None)
    monkeypatch.setattr(matcher.clip_encoder,'search_scenes',lambda *a,**k:rows[:1])
    draft=ScriptDraft(title='T',hook='H',segments=[{'id':1,'narration':'Guerrero rescata niño','visual_query_en':'warrior saves child'}])
    candidate=matcher.match_script('p',draft)[0].candidates[0]
    assert candidate.scene_id=='b' and candidate.match_method=='description' and not candidate.needs_review
    rows[1]['description_reviewed']=0
    assert matcher.match_script('p',draft)[0].candidates[0].scene_id=='a'
