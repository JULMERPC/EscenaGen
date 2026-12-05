from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from backend.core.db import db
from backend.main import app
from backend.models.timeline import DraftTimeline
from backend.services import timeline_recovery as recovery,timeline_service as timeline
from backend.tests.test_timeline import timeline_project


def payload(source,sequence=1,revision=0,end=1):
    return {'revision':revision,'sequence':sequence,'timeline':{'clips':[{'id':'c','asset_id':source['id'],'start':0,'end':end}]}}


def test_per_window_drafts_survive_restart_without_changing_saved_timeline(timeline_project):
    client,project,source=timeline_project
    url=f'/api/projects/{project}/timeline'
    assert client.put(f'{url}/drafts/window-a',json=payload(source)).status_code==200
    assert client.put(f'{url}/drafts/window-b',json=payload(source,end=1.5)).status_code==200
    assert timeline.get_timeline(project)['revision']==0
    # New app/client lifecycle reads durable data rather than runner memory.
    with TestClient(app) as reloaded:
        drafts=reloaded.get(f'{url}/drafts').json()
        assert {d['client_id'] for d in drafts}=={'window-a','window-b'}
        assert {d['timeline']['clips'][0]['end'] for d in drafts}=={1,1.5}
    other=client.post('/api/projects',json={'name':'Other','work_title':'Other'}).json()['id']
    assert client.get(f'/api/projects/{other}/timeline/drafts').json()==[]
    assert client.put(f'/api/projects/{other}/timeline/drafts/window-a',json=payload(source)).status_code==422


def test_late_autosave_and_stale_discard_cannot_erase_newer_draft(timeline_project):
    client,project,source=timeline_project
    url=f'/api/projects/{project}/timeline/drafts/window'
    assert client.put(url,json=payload(source,sequence=2,end=1.5)).status_code==200
    assert client.put(url,json=payload(source,sequence=1,end=1)).status_code==409
    assert client.put(url,json=payload(source,sequence=2,end=1)).status_code==409
    assert client.delete(url+'?sequence=1').status_code==409
    assert recovery.drafts(project)[0]['timeline']['clips'][0]['end']==1.5
    assert client.delete(url+'?sequence=2').status_code==204
    assert client.delete(url+'?sequence=2').status_code==204


def test_save_from_another_window_blocks_stale_draft_but_retains_previous_backup(timeline_project):
    client,project,source=timeline_project
    base=f'/api/projects/{project}/timeline'
    assert client.put(base+'/drafts/window',json=payload(source)).status_code==200
    assert client.put(base,json=payload(source)['timeline']|{'revision':0}).status_code==422 # strict schema
    saved=timeline.save_timeline(project,0,DraftTimeline.model_validate(payload(source)).timeline)
    assert saved['revision']==1
    assert client.put(base+'/drafts/window',json=payload(source,sequence=2)).status_code==409
    assert recovery.drafts(project)[0]['sequence']==1
    assert timeline.get_timeline(project)['revision']==1


def test_history_records_manual_and_direct_assistant_writes_atomically(timeline_project):
    client,project,source=timeline_project
    first=DraftTimeline.model_validate(payload(source)).timeline
    timeline.save_timeline(project,0,first)
    second=first.model_copy(deep=True);second.clips[0].end=1.5
    # Assistant commits use SQL inside a larger transaction: triggers cover it.
    with db() as conn:
        conn.execute('UPDATE timelines SET revision=2,payload=? WHERE project_id=?',(second.model_dump_json(),project))
    url=f'/api/projects/{project}/timeline/history'
    assert [x['revision'] for x in client.get(url).json()]==[2,1]
    old=client.get(url+'/1').json()
    assert old['timeline']['clips'][0]['end']==1
    assert timeline.get_timeline(project)['revision']==2 # reading history never applies it
    with db() as conn:
        with pytest.raises(RuntimeError):
            with db() as transaction:
                transaction.execute('UPDATE timelines SET revision=3 WHERE project_id=?',(project,))
                raise RuntimeError('rollback')
        assert conn.execute('SELECT count(*) FROM timeline_history WHERE project_id=?',(project,)).fetchone()[0]==2
    other=client.post('/api/projects',json={'name':'Other','work_title':'Other'}).json()['id']
    assert client.get(f'/api/projects/{other}/timeline/history/1').status_code==404


def test_concurrent_drafts_leave_the_newest_sequence(timeline_project):
    _,project,source=timeline_project
    with ThreadPoolExecutor(max_workers=4) as pool:
        def save(sequence):
            try:recovery.save_draft(project,'window',DraftTimeline.model_validate(payload(source,sequence=sequence)))
            except timeline.RevisionConflict:pass
        list(pool.map(save,[4,1,3,2]))
    assert recovery.drafts(project)[0]['sequence']==4
