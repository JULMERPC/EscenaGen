import re
from typing import Any

from ...core import repo
from ...models.intelligence import ScriptDraft, SegmentMatch
from ..visual_analysis import clip_encoder

_TOKEN_RE = re.compile(r"[a-záéíóúñü0-9]+", re.IGNORECASE)
_STOPWORDS = set('una uno unos unas los las del por para que como con sin sus esta este esto estos estas ese esa esos esas hay son ser fue eran las más muy pero porque donde cuando todo todos toda todas entre sobre hasta desde tiene tienen the and with for this that these those are was were from into have has'.split())


def _tokens(text: str) -> set[str]:
    return {token.lower() for token in _TOKEN_RE.findall(text or "") if len(token) > 2 and token.lower() not in _STOPWORDS}


def _overlap(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a)


def _text_candidates(
    project_id: str,
    query: str,
    *,
    top_k: int,
    media_id: str | None = None,
) -> list[dict[str, Any]]:
    query_tokens = _tokens(query)
    candidates: list[dict[str, Any]] = []
    for scene in repo.list_scenes(project_id, media_id):
        score = _overlap(query_tokens, _tokens(scene.get("transcript", "")))
        candidates.append(
            {
                "scene_id": scene["id"],
                "media_id": scene["media_id"],
                "idx": scene["idx"],
                "start_time": scene["start_time"],
                "end_time": scene["end_time"],
                "duration": scene["duration"],
                "transcript": scene.get("transcript", ""),
                "thumbnail_path": scene.get("thumbnail_path"),
                "score": round(score, 4),
                "match_method": "text" if score > 0 else "fallback",
            }
        )
    candidates.sort(key=lambda item: item["score"], reverse=True)
    return candidates[:top_k]


def _search_candidates(project_id: str, segment, top_k: int) -> list[dict[str, Any]]:
    try:
        results = clip_encoder.search_scenes(project_id, segment.visual_query_en, top_k=top_k)
        if results:
            return [{**item, 'match_method': 'visual'} for item in results]
    except (ImportError, ModuleNotFoundError):
        pass
    except ValueError:
        pass
    fallback_text = " ".join([segment.narration, *segment.keywords])
    return _text_candidates(project_id, fallback_text, top_k=top_k)


def match_script(
    project_id: str,
    draft: ScriptDraft,
    *,
    top_k: int = 5,
    spoiler_cutoff: float | None = None,
) -> list[SegmentMatch]:
    scenes = repo.list_scenes(project_id)
    if not scenes:
        raise ValueError("No scenes indexed for this project")
    max_start = max(scene["start_time"] for scene in scenes) or 1.0
    used: set[str] = set()
    results: list[SegmentMatch] = []

    for segment in draft.segments:
        selected_id = draft.selections.get(str(segment.id))
        if selected_id:
            scene = repo.get_scene(selected_id)
            if scene is None or scene["project_id"] != project_id:
                raise ValueError(f"Selected scene is missing for segment {segment.id}")
            segment.scene_ids = [scene["idx"]]
            used.add(selected_id)
            results.append(SegmentMatch(segment_id=segment.id, narration=segment.narration,
                candidates=[{**scene, "scene_id": scene["id"], "score": 1.0, 'match_method': 'manual'}]))
            continue
        candidates = _search_candidates(project_id, segment, top_k=max(top_k * 3, 15))

        narration_tokens = _tokens(segment.narration)
        adjusted: list[dict[str, Any]] = []
        for candidate in candidates:
            score = candidate["score"]
            score += 0.25 * _overlap(narration_tokens, _tokens(candidate.get("transcript", "")))
            if candidate["scene_id"] in used:
                score -= 0.35
            if spoiler_cutoff is not None and candidate["start_time"] > spoiler_cutoff * max_start:
                score -= 0.4
            if segment.scene_ids and candidate["idx"] in segment.scene_ids:
                score += 0.2
            enriched = dict(candidate)
            enriched["score"] = round(score, 4)
            adjusted.append(enriched)

        adjusted.sort(key=lambda item: item["score"], reverse=True)
        top = adjusted[:top_k]
        if top:
            used.add(top[0]["scene_id"])
            segment.scene_ids = [top[0]["idx"]]

        results.append(
            SegmentMatch(
                segment_id=segment.id,
                narration=segment.narration,
                candidates=top,
            )
        )

    return results


def match_metadata(matches):
    return {str(match.segment_id):{
        'method':match.candidates[0].match_method,
        'score':match.candidates[0].score,
        'candidates':[candidate.scene_id for candidate in match.candidates],
    } for match in matches if match.candidates}
