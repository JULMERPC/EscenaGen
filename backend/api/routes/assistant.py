from fastapi import APIRouter, HTTPException, Response

from ...core import repo
from ...core.db import db
from ...core.jobs import runner
from ...models.assistant import ProposalRequest, ProposalAction, EditPlan
from ...services import edit_assistant as service
from ...services.timeline_service import RevisionConflict
from ...services.qwen_edit_planner import availability

router = APIRouter(prefix='/api/projects/{project_id}/assistant', tags=['edit-assistant'])


def require_project(project_id):
    if not repo.get_project(project_id):
        raise HTTPException(404, 'Project not found')


def execute(action):
    try:
        return action()
    except RevisionConflict as exc:
        raise HTTPException(409,str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc


@router.get('/capabilities')
def capabilities(project_id: str):
    require_project(project_id)
    return {**availability(),
            'modes':service.MODE_GUIDES,'plan_schema':EditPlan.model_json_schema()}


@router.post('/proposals', status_code=201)
def propose(project_id: str, payload: ProposalRequest, response: Response):
    require_project(project_id)
    if payload.provider == 'qwen':
        state = availability()
        if not state['model_connected']:
            raise HTTPException(409, state['message'])
        # Reject invalid/stale inputs before occupying the inference queue.
        def validate():
            if service.timeline_service.get_timeline(project_id)['revision'] != payload.revision:
                raise RevisionConflict('El montaje cambió. Recarga antes de preparar la propuesta.')
            service.timeline_service.validate(project_id,payload.timeline)
        execute(validate)
        job_id = runner.submit('edit-assistant', service.propose, project_id, payload, project_id=project_id)
        response.status_code = 202
        return {'job_id':job_id}
    return execute(lambda:service.propose(project_id,payload))


@router.get('/proposals')
def history(project_id: str):
    require_project(project_id)
    with db() as conn:
        rows=conn.execute('SELECT * FROM edit_proposals WHERE project_id=? ORDER BY created_at DESC LIMIT 12',(project_id,)).fetchall()
    return [service._public(row) for row in rows]


@router.post('/proposals/{proposal_id}/apply')
def apply(project_id: str, proposal_id: str, payload: ProposalAction):
    require_project(project_id)
    return execute(lambda:service.commit_proposal(project_id,proposal_id,payload))


@router.post('/proposals/{proposal_id}/undo')
def undo(project_id: str, proposal_id: str, payload: ProposalAction):
    require_project(project_id)
    return execute(lambda:service.commit_proposal(project_id,proposal_id,payload,undo=True))


@router.post('/proposals/{proposal_id}/discard')
def discard(project_id: str, proposal_id: str):
    require_project(project_id)
    with db() as conn:
        row=conn.execute("UPDATE edit_proposals SET status='discarded' WHERE id=? AND project_id=? AND status='proposed'",(proposal_id,project_id))
        if row.rowcount != 1:
            raise HTTPException(409,'La propuesta no está pendiente o no pertenece a este proyecto')
    return service.get_proposal(project_id,proposal_id)
