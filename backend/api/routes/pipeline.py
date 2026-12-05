from fastapi import APIRouter, HTTPException

from ...core import repo
from ...core.jobs import runner
from ...models.intelligence import GenerateVideoRequest, ScriptDraft
from ...models.schemas import JobOut
from ...services.pipeline import generate_video
from ...services.script_generation.curiosity import validate_curiosity_narration

router = APIRouter(prefix="/api/projects/{project_id}", tags=["pipeline"])


@router.post("/generate", response_model=JobOut, status_code=202)
def generate(project_id: str, payload: GenerateVideoRequest | None = None) -> dict:
    project=repo.get_project(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    options = payload or GenerateVideoRequest()
    if project.get('video_mode')=='curiosities':
        if not project.get('facts_and_sources','').strip():
            raise HTTPException(422,'Añade la pregunta, los hechos y sus fuentes en Guion y voz.')
        if options.script_id:
            script=repo.get_script(options.script_id)
            if not script or script['project_id']!=project_id:
                raise HTTPException(404,'El guion no pertenece al proyecto')
            if script['payload'].get('meta',{}).get('video_mode','narrated')!='curiosities':
                raise HTTPException(422,'El guion pertenece a otro objetivo. Genera o guarda un guion de curiosidades antes de renderizar.')
            try:
                validate_curiosity_narration(ScriptDraft.model_validate(script['payload']),project)
            except ValueError as exc:
                raise HTTPException(422,str(exc)) from exc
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
