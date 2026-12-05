"""Per-window drafts never overwrite saved edits; committed versions are immutable."""
import json
import re

from ..core import repo
from ..core.db import db
from . import timeline_service as timeline


def client_id(value):
    if not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',value):
        raise ValueError('Identificador de borrador no válido')
    return value


def drafts(project_id):
    with db() as conn:
        rows=conn.execute('SELECT * FROM timeline_drafts WHERE project_id=? ORDER BY updated_at DESC LIMIT 30',(project_id,)).fetchall()
    return [{'client_id':r['client_id'],'revision':r['base_revision'],'sequence':r['sequence'],
             'timeline':json.loads(r['payload']),'updated_at':r['updated_at']} for r in rows]


def save_draft(project_id, client, request):
    client_id(client)
    timeline.validate(project_id,request.timeline)
    payload=request.timeline.model_dump_json()
    with db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        saved=conn.execute('SELECT revision FROM timelines WHERE project_id=?',(project_id,)).fetchone()
        revision=saved['revision'] if saved else 0
        if revision != request.revision:
            raise timeline.RevisionConflict('El montaje guardado cambió en otra ventana. El respaldo local se conserva.')
        old=conn.execute('SELECT sequence,payload FROM timeline_drafts WHERE project_id=? AND client_id=?',(project_id,client)).fetchone()
        if old and (old['sequence']>request.sequence or (old['sequence']==request.sequence and old['payload']!=payload)):
            raise timeline.RevisionConflict('Ya existe un borrador más reciente de esta ventana.')
        stamp=repo.now()
        conn.execute('INSERT INTO timeline_drafts VALUES(?,?,?,?,?,?) ON CONFLICT(project_id,client_id) DO UPDATE SET base_revision=excluded.base_revision,sequence=excluded.sequence,payload=excluded.payload,updated_at=excluded.updated_at',
                     (project_id,client,request.revision,request.sequence,payload,stamp))
    return {'client_id':client,'revision':request.revision,'sequence':request.sequence,'updated_at':stamp}


def discard_draft(project_id, client, sequence):
    client_id(client)
    with db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        row=conn.execute('SELECT sequence FROM timeline_drafts WHERE project_id=? AND client_id=?',(project_id,client)).fetchone()
        if row and row['sequence']>sequence:
            raise timeline.RevisionConflict('El borrador cambió en otra ventana. Actualiza antes de descartarlo.')
        conn.execute('DELETE FROM timeline_drafts WHERE project_id=? AND client_id=?',(project_id,client))


def history(project_id):
    with db() as conn:
        rows=conn.execute('SELECT revision,payload,created_at FROM timeline_history WHERE project_id=? ORDER BY revision DESC LIMIT 50',(project_id,)).fetchall()
    result=[]
    for row in rows:
        doc=json.loads(row['payload'])
        result.append({'revision':row['revision'],'created_at':row['created_at'],
                       'duration':round(sum(c['end']-c['start'] for c in doc['clips']),3),'clips':len(doc['clips'])})
    return result


def version(project_id, revision):
    with db() as conn:
        row=conn.execute('SELECT payload FROM timeline_history WHERE project_id=? AND revision=?',(project_id,revision)).fetchone()
    return {'revision':revision,'timeline':json.loads(row['payload'])} if row else None
