from fastapi import APIRouter, HTTPException

from ...core import repo
from ...core.jobs import runner
from ...models.intelligence import GenerateVideoRequest
from ...models.schemas import JobOut
from ...services.pipeline import generate_video

router = APIRouter(prefix="/api/projects/{project_id}", tags=["pipeline"])


@router.post("/generate", response_model=JobOut, status_code=202)
def generate(project_id: str, payload: GenerateVideoRequest | None = None) -> dict:
    if repo.get_project(project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    options = payload or GenerateVideoRequest()
    job_id = runner.submit(
        "generate_video",
        generate_video,
        project_id,
        model=options.model,
        voice=options.voice,
        music=options.music,
        spoiler_cutoff=options.spoiler_cutoff,
        script_id=options.script_id,
        framing=options.framing,
        narration_path=options.narration_path,
        project_id=project_id,
    )
    job = runner.get(job_id)
    if job is None:
        raise HTTPException(status_code=500, detail="Could not enqueue job")
    return job
