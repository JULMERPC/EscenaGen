import json
import uuid
from datetime import datetime, timezone
from typing import Any

from .db import db


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _row(row: Any) -> dict[str, Any]:
    return dict(row)


def create_project(data: dict[str, Any]) -> dict[str, Any]:
    project_id = uuid.uuid4().hex
    ts = now()
    with db() as conn:
        conn.execute(
            "INSERT INTO projects (id, name, work_title, synopsis, duration_target, style,"
            " spoiler_level, voice, status, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                project_id,
                data["name"],
                data["work_title"],
                data.get("synopsis", ""),
                data["duration_target"],
                data["style"],
                data["spoiler_level"],
                data["voice"],
                "created",
                ts,
                ts,
            ),
        )
        row = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
        conn.execute('UPDATE projects SET video_mode=?,facts_and_sources=?,output_format=? WHERE id=?',(data.get('video_mode','narrated'),data.get('facts_and_sources',''),data.get('output_format','vertical'),project_id))
        row = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
    return _row(row)


def get_project(project_id: str) -> dict[str, Any] | None:
    with db() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id=? AND video_mode IN ('narrated','original','curiosities')", (project_id,)).fetchone()
    return _row(row) if row else None


def list_projects() -> list[dict[str, Any]]:
    with db() as conn:
        # Retired workflows retain their saved records without entering this editor.
        rows = conn.execute("SELECT * FROM projects WHERE video_mode IN ('narrated','original','curiosities') ORDER BY created_at DESC").fetchall()
    return [_row(r) for r in rows]


def set_project_status(project_id: str, status: str) -> None:
    with db() as conn:
        conn.execute(
            "UPDATE projects SET status=?, updated_at=? WHERE id=?", (status, now(), project_id)
        )


def set_project_objective(project_id,video_mode,facts_and_sources,output_format=None):
    with db() as conn:
        conn.execute('UPDATE projects SET video_mode=?,facts_and_sources=?,output_format=COALESCE(?,output_format),updated_at=? WHERE id=?',(video_mode,facts_and_sources,output_format,now(),project_id))
    return get_project(project_id)


def set_project_voice(project_id: str, voice: str) -> dict:
    with db() as conn:
        conn.execute('UPDATE projects SET voice=?, updated_at=? WHERE id=?', (voice, now(), project_id))
    return get_project(project_id)


def add_media(project_id: str, path: str, filename: str, sha256: str, probe: dict[str, Any]) -> dict[str, Any]:
    media_id = uuid.uuid4().hex
    ts = now()
    with db() as conn:
        conn.execute(
            "INSERT INTO media (id, project_id, path, filename, sha256, duration, width, height,"
            " fps, video_codec, audio_codec, audio_streams, subtitle_streams, language, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                media_id,
                project_id,
                path,
                filename,
                sha256,
                probe.get("duration"),
                probe.get("width"),
                probe.get("height"),
                probe.get("fps"),
                probe.get("video_codec"),
                probe.get("audio_codec"),
                probe.get("audio_streams", 0),
                probe.get("subtitle_streams", 0),
                probe.get("language"),
                ts,
            ),
        )
        row = conn.execute("SELECT * FROM media WHERE id=?", (media_id,)).fetchone()
    return _row(row)


def list_media(project_id: str) -> list[dict[str, Any]]:
    with db() as conn:
        rows = conn.execute(
            "SELECT * FROM media WHERE project_id=? ORDER BY created_at", (project_id,)
        ).fetchall()
    return [_row(r) for r in rows]


def get_media(media_id: str) -> dict[str, Any] | None:
    with db() as conn:
        row = conn.execute("SELECT * FROM media WHERE id=?", (media_id,)).fetchone()
    return _row(row) if row else None


def replace_scenes(
    project_id: str,
    media_id: str,
    scenes: list[dict[str, Any]],
) -> None:
    ts = now()
    with db() as conn:
        conn.execute("DELETE FROM scenes WHERE media_id=?", (media_id,))
        for scene in scenes:
            conn.execute(
                "INSERT INTO scenes (id, project_id, media_id, idx, start_time, end_time, duration,"
                " thumbnail_path, frame_paths, transcript, embedding_path, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    uuid.uuid4().hex,
                    project_id,
                    media_id,
                    scene["index"],
                    scene["start"],
                    scene["end"],
                    scene["duration"],
                    scene.get("thumbnail_path"),
                    json.dumps(scene.get("frame_paths", [])),
                    scene.get("transcript", ""),
                    scene.get("embedding_path"),
                    ts,
                ),
            )


def list_scenes(project_id: str, media_id: str | None = None) -> list[dict[str, Any]]:
    query = "SELECT * FROM scenes WHERE project_id=?"
    params: list[Any] = [project_id]
    if media_id:
        query += " AND media_id=?"
        params.append(media_id)
    query += " ORDER BY start_time"
    with db() as conn:
        rows = conn.execute(query, params).fetchall()
    result = []
    for row in rows:
        item = _row(row)
        item["frame_paths"] = json.loads(item.get("frame_paths") or "[]")
        result.append(item)
    return result


def get_scene(scene_id: str) -> dict[str, Any] | None:
    with db() as conn:
        row = conn.execute("SELECT * FROM scenes WHERE id=?", (scene_id,)).fetchone()
    if not row:
        return None
    item = _row(row)
    item["frame_paths"] = json.loads(item.get("frame_paths") or "[]")
    return item

def upsert_transcript(project_id: str, media_id: str, transcript: dict[str, Any]) -> None:
    with db() as conn:
        conn.execute(
            "INSERT INTO transcripts (media_id, project_id, language, language_probability,"
            " duration, segments, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(media_id) DO UPDATE SET language=excluded.language,"
            " language_probability=excluded.language_probability, duration=excluded.duration,"
            " segments=excluded.segments, created_at=excluded.created_at",
            (
                media_id,
                project_id,
                transcript.get("language"),
                transcript.get("language_probability"),
                transcript.get("duration"),
                json.dumps(transcript.get("segments", []), ensure_ascii=False),
                now(),
            ),
        )


def get_transcript(media_id: str) -> dict[str, Any] | None:
    with db() as conn:
        row = conn.execute("SELECT * FROM transcripts WHERE media_id=?", (media_id,)).fetchone()
    if not row:
        return None
    item = _row(row)
    item["segments"] = json.loads(item.get("segments") or "[]")
    return item


def update_scene_transcript(scene_id: str, text: str) -> None:
    with db() as conn:
        conn.execute("UPDATE scenes SET transcript=? WHERE id=?", (text, scene_id))


def set_scene_embedding(scene_id: str, path: str) -> None:
    with db() as conn:
        conn.execute("UPDATE scenes SET embedding_path=? WHERE id=?", (path, scene_id))


def set_scene_frames(scene_id: str,paths: list[str]) -> None:
    with db() as conn:
        conn.execute('UPDATE scenes SET frame_paths=? WHERE id=?',(json.dumps(paths),scene_id))


def save_script(project_id: str, model: str, payload: dict[str, Any]) -> dict[str, Any]:
    script_id = uuid.uuid4().hex
    with db() as conn:
        conn.execute(
            "INSERT INTO scripts (id, project_id, model, payload, created_at) VALUES (?, ?, ?, ?, ?)",
            (script_id, project_id, model, json.dumps(payload, ensure_ascii=False), now()),
        )
        row = conn.execute("SELECT * FROM scripts WHERE id=?", (script_id,)).fetchone()
    item = _row(row)
    item["payload"] = json.loads(item["payload"])
    return item


def get_script(script_id: str) -> dict[str, Any] | None:
    with db() as conn:
        row = conn.execute("SELECT * FROM scripts WHERE id=?", (script_id,)).fetchone()
    if not row:
        return None
    item = _row(row)
    item["payload"] = json.loads(item["payload"])
    return item


def get_latest_script(project_id: str) -> dict[str, Any] | None:
    with db() as conn:
        row = conn.execute(
            "SELECT * FROM scripts WHERE project_id=? ORDER BY created_at DESC LIMIT 1",
            (project_id,),
        ).fetchone()
    if not row:
        return None
    item = _row(row)
    item["payload"] = json.loads(item["payload"])
    return item


def update_script(script_id: str, payload: dict[str, Any]) -> None:
    with db() as conn:
        conn.execute(
            "UPDATE scripts SET payload=? WHERE id=?",
            (json.dumps(payload, ensure_ascii=False), script_id),
        )


def get_job(job_id: str) -> dict[str, Any] | None:
    with db() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not row:
        return None
    item = _row(row)
    item["result"] = json.loads(item.get("result") or "null")
    return item


def save_render(project_id: str, path: str, status: str = "done") -> dict[str, Any]:
    render_id = uuid.uuid4().hex
    with db() as conn:
        conn.execute(
            "INSERT INTO renders (id, project_id, path, status, created_at) VALUES (?, ?, ?, ?, ?)",
            (render_id, project_id, path, status, now()),
        )
        row = conn.execute("SELECT * FROM renders WHERE id=?", (render_id,)).fetchone()
    return _row(row)


def list_renders(project_id: str) -> list[dict[str, Any]]:
    with db() as conn:
        rows = conn.execute(
            "SELECT * FROM renders WHERE project_id=? ORDER BY created_at DESC",
            (project_id,),
        ).fetchall()
    return [_row(row) for row in rows]
