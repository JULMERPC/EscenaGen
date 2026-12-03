from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from ...core import repo
from ...core.jobs import runner
from ...models.intelligence import RenderOut, RenderRequest
from ...models.schemas import JobOut
from ...services.rendering.project_render import run_render

router = APIRouter(prefix="/api/projects/{project_id}", tags=["render"])


def _require_project(project_id: str) -> None:
    if repo.get_project(project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")


@router.post("/render", response_model=JobOut, status_code=202)
def render(project_id: str, payload: RenderRequest) -> dict:
    _require_project(project_id)
    job_id = runner.submit(
        "render",
        run_render,
        project_id,
        payload.model_dump(),
        project_id=project_id,
    )
    return runner.get(job_id)


@router.get("/renders")
def list_renders(project_id: str) -> list[dict]:
    _require_project(project_id)
    return repo.list_renders(project_id)


@router.get("/renders/{render_id}/file")
def render_file(project_id: str, render_id: str) -> FileResponse:
    _require_project(project_id)
    render = next((item for item in repo.list_renders(project_id) if item["id"] == render_id), None)
    if render is None:
        raise HTTPException(status_code=404, detail="Render not found")
    path = Path(render["path"])
    if not path.exists():
        raise HTTPException(status_code=404, detail="Render file is missing on disk")
    return FileResponse(path, media_type="video/mp4", filename=path.name)
