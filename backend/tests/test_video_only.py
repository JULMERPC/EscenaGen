"""Retiring a workflow must not break existing video projects or erase data."""
from fastapi.testclient import TestClient
from backend.main import app
from backend.core import repo
from backend.core.db import db,init_db


def test_only_video_objectives_and_routes_are_exposed():
    with TestClient(app) as client:
        for mode in ('narrated','original','curiosities'):
            response=client.post('/api/projects',json=dict(name='Video '+mode,work_title='Reference',video_mode=mode))
            assert response.status_code==201
            assert client.get('/api/projects/'+response.json()['id']).status_code==200
        assert client.post('/api/projects',json=dict(name='Retired',work_title='Reference',video_mode='chapter_summary')).status_code==422
        assert all('/chapters' not in path for path in client.get('/openapi.json').json()['paths'])


def test_retired_projects_are_hidden_without_deleting_their_content():
    with TestClient(app) as client:
        project=client.post('/api/projects',json=dict(name='Archived workflow',work_title='Reference')).json()
        script=repo.save_script(project['id'],'manual',dict(title='Saved story',segments=[]))
        with db() as conn:conn.execute('UPDATE projects SET video_mode=? WHERE id=?',('chapter_summary',project['id']))
        init_db()
        assert project['id'] not in {p['id'] for p in client.get('/api/projects').json()}
        assert client.get('/api/projects/'+project['id']).status_code==404
        with db() as conn:
            assert conn.execute('SELECT name FROM projects WHERE id=?',(project['id'],)).fetchone()['name']==project['name']
            assert conn.execute('SELECT id FROM scripts WHERE id=?',(script['id'],)).fetchone()
