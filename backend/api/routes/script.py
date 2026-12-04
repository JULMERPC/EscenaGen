from fastapi import APIRouter, HTTPException

from ...core import repo
from ...core.jobs import runner
from ...models.intelligence import (
    ManualSceneRequest,
    MatchRequest,
    ScriptDraft,
    ScriptGenerateRequest,
    ScriptOut,
    SegmentMatch,
)
from ...models.schemas import JobOut
from ...services.clip_matching.matcher import match_script, match_metadata
from ...services.script_generation.script_service import run_generate_script

router = APIRouter(prefix="/api/projects/{project_id}", tags=["script"])


def _require_project(project_id: str) -> dict:
    project = repo.get_project(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@router.post("/script/generate", response_model=JobOut, status_code=202)
def generate(project_id: str, payload: ScriptGenerateRequest | None = None) -> dict:
    _require_project(project_id)
    options = payload or ScriptGenerateRequest()
    job_id = runner.submit(
        "script_generation",
        run_generate_script,
        project_id,
        model=options.model,
        temperature=options.temperature,
        project_id=project_id,
    )
    return runner.get(job_id)


@router.get("/script", response_model=ScriptOut)
def get_script(project_id: str) -> dict:
    _require_project(project_id)
    script = repo.get_latest_script(project_id)
    if script is None:
        raise HTTPException(status_code=404, detail="No script generated yet")
    return script


@router.put("/script", response_model=ScriptOut)
def update_script(project_id: str, draft: ScriptDraft) -> dict:
    _require_project(project_id)
    script = repo.get_latest_script(project_id)
    payload = draft.model_dump()
    if script is None:
        return repo.save_script(project_id, "manual", payload)
    payload["meta"] = script["payload"].get("meta", {})
    # Keep displayed assignments only while their narration and visual query
    # still match the saved version. Manual choices remain separate.
    old_segments={s['id']:s for s in script['payload'].get('segments',[])}
    unchanged=[str(s['id']) for s in payload['segments'] if s['id'] in old_segments and
               all(s.get(k)==old_segments[s['id']].get(k) for k in ('narration','visual_query_en'))]
    payload['matches']={key:value for key,value in script['payload'].get('matches',{}).items() if key in unchanged}
    payload['match_details']={key:value for key,value in script['payload'].get('match_details',{}).items() if key in unchanged}
    repo.update_script(script["id"], payload)
    script["payload"] = payload
    return script


@router.post("/script/match", response_model=list[SegmentMatch])
def match(project_id: str, payload: MatchRequest | None = None) -> list[SegmentMatch]:
    _require_project(project_id)
    script = repo.get_latest_script(project_id)
    if script is None:
        raise HTTPException(status_code=404, detail="No script generated yet")

    options = payload or MatchRequest()
    try:
        draft = ScriptDraft.model_validate(script["payload"])
        results = match_script(
            project_id,
            draft,
            top_k=options.top_k,
            spoiler_cutoff=options.spoiler_cutoff,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    payload_out = draft.model_dump()
    payload_out["meta"] = script["payload"].get("meta", {})
    payload_out['matches']={str(result.segment_id):result.candidates[0].scene_id for result in results if result.candidates}
    payload_out['match_details']=match_metadata(results)
    repo.update_script(script["id"], payload_out)
    return results


@router.post("/script/segments/{segment_id}/scene", response_model=ScriptOut)
def set_segment_scene(project_id: str, segment_id: int, payload: ManualSceneRequest) -> dict:
    _require_project(project_id)
    script = repo.get_latest_script(project_id)
    if script is None:
        raise HTTPException(status_code=404, detail="No script generated yet")

    scene = repo.get_scene(payload.scene_id)
    if scene is None or scene["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Scene not found for this project")

    draft = ScriptDraft.model_validate(script["payload"])
    target = next((segment for segment in draft.segments if segment.id == segment_id), None)
    if target is None:
        raise HTTPException(status_code=404, detail="Segment not found")

    target.scene_ids = [scene["idx"]]
    payload_out = draft.model_dump()
    payload_out["meta"] = script["payload"].get("meta", {})
    payload_out["selections"] = script["payload"].get("selections", {})
    payload_out["selections"][str(segment_id)] = scene["id"]
    payload_out['matches']=script['payload'].get('matches',{})
    payload_out['match_details']=script['payload'].get('match_details',{})
    repo.update_script(script["id"], payload_out)
    script["payload"] = payload_out
    return script
