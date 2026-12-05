from types import SimpleNamespace
import numpy as np
import pytest
import subprocess
from backend.services.clip_matching import scene_plan
from backend.services.visual_analysis.clip_encoder import frame_similarity,needs_index
from backend.services.clip_matching import matcher
from backend.models.intelligence import ScriptDraft


def setup_scenes(monkeypatch):
    rows={'a':{'id':'a','project_id':'p','media_id':'m','start_time':0,'end_time':1},
          'b':{'id':'b','project_id':'p','media_id':'m','start_time':3,'end_time':4}}
    monkeypatch.setattr(scene_plan.repo,'get_scene',rows.get)
    monkeypatch.setattr(scene_plan.repo,'get_media',lambda _: {'project_id':'p','path':'source.mp4','duration':10})
    return [SimpleNamespace(scene_id=s) for s in rows]


def test_narration_uses_explicit_scenes_without_crossing_the_gap(monkeypatch):
    candidates=setup_scenes(monkeypatch)
    clips,plan=scene_plan.plan_segment('p',1,candidates,1.7,'blur')
    assert [(c.start,c.end) for c in clips]==[(0,1),(3,3.7)]
    assert sum(c.duration for c in clips)==pytest.approx(1.7)
    assert all(p['held_seconds']==0 for p in plan)


def test_short_manual_choice_is_not_replaced_and_hold_is_explicit(monkeypatch):
    candidates=setup_scenes(monkeypatch)
    clips,plan=scene_plan.plan_segment('p',1,candidates,2.5,'cover','b')
    assert len(clips)==1 and clips[0].start==3 and clips[0].end==4
    assert clips[0].duration==2.5 and plan[0]['held_seconds']==1.5 and plan[0]['manual']


def test_insufficient_sources_hold_last_frame_without_reading_new_shots(monkeypatch):
    clips,plan=scene_plan.plan_segment('p',1,setup_scenes(monkeypatch),3,'blur')
    assert [(c.start,c.end) for c in clips]==[(0,1),(3,4)]
    assert sum(c.duration for c in clips)==3 and plan[-1]['held_seconds']==1
    with pytest.raises(ValueError):scene_plan.plan_segment('foreign',1,[SimpleNamespace(scene_id='a')],1,'blur')


def test_multiframe_similarity_preserves_a_short_visual_event_and_old_indexes(tmp_path):
    query=np.array([1.,0.]);frames=np.array([[0.,1.],[1.,0.],[0.,1.]])
    assert frame_similarity(frames,query)==pytest.approx(.8)
    assert frame_similarity(np.array([1.,0.]),query)==pytest.approx(1)
    old=tmp_path/'old.npy';new=tmp_path/'new.npy';np.save(old,frames[0]);np.save(new,frames)
    assert needs_index({'embedding_path':str(old)})
    assert not needs_index({'embedding_path':str(new)})
    with pytest.raises(ValueError):frame_similarity(np.array([[float('nan'),0]]),query)


@pytest.mark.parametrize('probability,expected',[(.9,'b'),(.2,'a')])
def test_dialogue_helps_ranking_only_when_transcription_is_reliable(monkeypatch,probability,expected):
    rows=[{'scene_id':sid,'id':sid,'media_id':'m','idx':i,'start_time':i,'end_time':i+1,'duration':1,
           'score':score,'transcript':text} for i,(sid,score,text) in enumerate([('a',.3,'Otro diálogo'),('b',.2,'Guerrero rescata niño')])]
    monkeypatch.setattr(matcher.repo,'list_scenes',lambda *a,**k:rows)
    monkeypatch.setattr(matcher.repo,'list_media',lambda *a:[{'id':'m'}])
    monkeypatch.setattr(matcher.repo,'get_transcript',lambda *a:{'language_probability':probability})
    monkeypatch.setattr(matcher.clip_encoder,'search_scenes',lambda *a,**k:rows)
    draft=ScriptDraft(title='T',hook='H',segments=[{'id':1,'narration':'Guerrero rescata niño','visual_query_en':'a warrior saves a child'}])
    match=matcher.match_script('p',draft)[0]
    assert match.candidates[0].scene_id==expected
    low=next(c for c in match.candidates if c.scene_id=='b')
    assert low.needs_review==(probability<.6)


def test_render_does_not_include_unselected_intervening_scene(tmp_path,monkeypatch):
    from backend.core.config import settings
    from backend.services.rendering.ffmpeg_renderer import render_vertical
    source=tmp_path/'shots.mp4'
    subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i','color=red:s=160x240:r=30:d=1',
                    '-f','lavfi','-i','color=green:s=160x240:r=30:d=2','-f','lavfi','-i','color=blue:s=160x240:r=30:d=1',
                    '-filter_complex','[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]','-map','[v]','-c:v','libx264',str(source)],check=True)
    candidates=setup_scenes(monkeypatch)
    monkeypatch.setattr(scene_plan.repo,'get_media',lambda _: {'project_id':'p','path':str(source),'duration':4})
    clips,_=scene_plan.plan_segment('p',1,candidates,1.5,'cover')
    monkeypatch.setattr(settings,'render_width',160);monkeypatch.setattr(settings,'render_height',240)
    result=render_vertical(clips,tmp_path/'result.mp4')
    raw=subprocess.run(['ffmpeg','-v','error','-ss','1.2','-i',result['path'],'-frames:v','1','-vf','scale=1:1','-f','rawvideo','-pix_fmt','rgb24','pipe:1'],capture_output=True,check=True).stdout
    assert raw[2]>180 and raw[1]<80 and raw[0]<80
    assert result['duration']==pytest.approx(1.5,abs=.04)
