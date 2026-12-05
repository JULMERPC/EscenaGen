import logging
import uuid
from pathlib import Path
from typing import Any

from ...core import repo
from ...core.config import settings
from ..subtitles.generator import write_ass
from .ffmpeg_renderer import Clip, render_vertical

logger = logging.getLogger("ai-recap.project-render")


def _resolve_path(raw: str | None) -> str | None:
    if not raw:
        return None
    candidate = Path(raw)
    if not candidate.is_absolute():
        candidate = settings.root / candidate
    if not candidate.exists():
        raise ValueError(f"File not found: {raw}")
    return str(candidate)


def resolve_clips(project_id: str, items: list[dict[str, Any]]) -> list[Clip]:
    clips: list[Clip] = []
    for item in items:
        if item.get("scene_id"):
            scene = repo.get_scene(item["scene_id"])
            if scene is None or scene["project_id"] != project_id:
                raise ValueError(f"Scene not found in project: {item['scene_id']}")
            media = repo.get_media(scene["media_id"])
            if media is None:
                raise ValueError("Scene media is missing")
            start = item["start"] if item.get("start") is not None else scene["start_time"]
            end = item["end"] if item.get("end") is not None else scene["end_time"]
            path = media["path"]
        else:
            path = _resolve_path(item.get("path"))
            if not path:
                raise ValueError("Each clip needs scene_id or path")
            start = float(item.get("start") or 0.0)
            end = item.get("end")
            if end is None:
                raise ValueError("Clips without scene_id need an explicit end")

        start = float(start)
        end = float(end)
        if end <= start:
            raise ValueError(f"Invalid clip range {start}-{end}")
        clips.append(Clip(path=path, start=start, end=end, mode=item.get("mode", "cover")))
    return clips


def run_render(project_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    project = repo.get_project(project_id)
    if project is None:
        raise ValueError("Project not found")

    repo.set_project_status(project_id, "rendering")
    try:
        from ..output_format import dimensions
        width,height=dimensions(project.get('output_format','vertical'))
        clips = resolve_clips(project_id, payload["clips"])
        narration = _resolve_path(payload.get("narration_path"))
        music = _resolve_path(payload.get("music_path"))

        subtitle_path: str | None = None
        lines = payload.get("subtitle_lines")
        if lines:
            render_dir = settings.path("projects", project_id, "render")
            subtitle_path = str(
                write_ass(
                    lines,
                    render_dir / f"subs_{uuid.uuid4().hex[:8]}.ass",
                    width=width,height=height,font_size=round(72*height/1920),margin_v=round(300*height/1920),
                )
            )

        output = settings.path("output") / f"{project_id}_{uuid.uuid4().hex[:8]}.mp4"
        result = render_vertical(
            clips,
            output,
            narration=narration,
            music=music,
            subtitles=subtitle_path,
            codec=payload.get("codec") or settings.render_codec,
            width=width,height=height,
        )
        render = repo.save_render(project_id, result["path"])
        repo.set_project_status(project_id, "rendered")
        return {**result, "id": render["id"]}
    except Exception:
        repo.set_project_status(project_id, "error")
        raise
