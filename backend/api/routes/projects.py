from fastapi import APIRouter, HTTPException

from ...core import repo
from ...models.schemas import ProjectCreate, ProjectOut, ProjectObjective

router = APIRouter(prefix="/api/projects", tags=["projects"])


@router.put('/{project_id}/objective',response_model=ProjectOut)
def objective(project_id: str,payload: ProjectObjective):
    if not repo.get_project(project_id):
        raise HTTPException(404,'Project not found')
    return repo.set_project_objective(project_id,payload.video_mode,payload.facts_and_sources,payload.output_format)


@router.post("", response_model=ProjectOut, status_code=201)
def create_project(payload: ProjectCreate) -> dict:
    return repo.create_project(payload.model_dump())


@router.get("", response_model=list[ProjectOut])
def list_projects() -> list[dict]:
    return repo.list_projects()


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: str) -> dict:
    project = repo.get_project(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project
