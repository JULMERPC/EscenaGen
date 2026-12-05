import logging
import subprocess
import uuid
from pathlib import Path
from typing import Any, Callable

from ..core import repo
from ..core.config import settings
from .clip_matching.matcher import match_script, match_metadata
from .rendering.ffmpeg_renderer import Clip, render_vertical
from .script_generation.script_service import run_generate_script
from .subtitles.generator import write_ass, write_srt, narration_chunks
from .text_to_speech import tts_service
from .transcription.whisper_service import run_transcription
from .visual_analysis import clip_encoder
from .scene_detection.detector import process_media_scenes
from .transcription.whisper_service import associate_transcript_with_scenes
from ..models.intelligence import ScriptDraft
from .script_generation.curiosity import validate_curiosity_narration
from .subtitles.alignment import align_narration
from .transcription.whisper_service import transcribe_media
from .media_probe import sha256_file

logger = logging.getLogger("ai-recap.pipeline")

Progress = Callable[[str, float], None] | None


def _noop(_message: str, _progress: float) -> None:
    pass


def _concat_wavs(paths: list[str], out_path: Path) -> Path:
    if len(paths) == 1:
        import shutil

        shutil.copyfile(paths[0], out_path)
        return out_path
    list_file = out_path.with_suffix(".txt")
    list_file.write_text(
        "\n".join(f"file '{Path(path).as_posix()}'" for path in paths) + "\n",
        encoding="utf-8",
    )
    proc = subprocess.run(
        [
            settings.ffmpeg_bin,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(list_file),
            "-c",
            "copy",
            str(out_path),
        ],
        capture_output=True,
        text=True,
        timeout=600,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip()[-500:] or "audio concat failed")
    return out_path


def _ensure_transcripts(project_id: str, progress: Progress) -> None:
    media_items = repo.list_media(project_id)
    if not media_items:
        raise ValueError("Project has no media")
    for index, media in enumerate(media_items):
        if repo.get_transcript(media["id"]) is None:
            progress(f"Transcribiendo {media['filename']}", 0.1 + 0.2 * index / len(media_items))
            run_transcription(project_id, media["id"], None)


def _ensure_embeddings(project_id: str, progress: Progress) -> None:
    media_items = repo.list_media(project_id)
    for index, media in enumerate(media_items):
        scenes = repo.list_scenes(project_id, media["id"])
        if scenes and any(clip_encoder.needs_index(scene) for scene in scenes):
            progress(f"Analizando imágenes de {media['filename']}", 0.45 + 0.08 * index / len(media_items))
            try:
                clip_encoder.embed_project_scenes(project_id, media["id"],progress=lambda message,fraction:progress(message,.45+.08*(index+fraction)/len(media_items)))
            except (ImportError, ModuleNotFoundError) as exc:
                logger.warning("CLIP unavailable (%s); using transcript matching", exc)
                return


def generate_video(
    project_id: str,
    *,
    model: str | None = None,
    voice: str | None = None,
    music: str | None = None,
    spoiler_cutoff: float | None = None,
    script_id: str | None = None,
    framing: str = "cover",
    narration_path: str | None = None,
    progress: Progress = None,
) -> dict[str, Any]:
    progress = progress or _noop
    imported_narration = bool(narration_path)
    project = repo.get_project(project_id)
    if project is None:
        raise ValueError("Project not found")
    if narration_path and not script_id:
        raise ValueError("Para importar una narración, selecciona el guion actual correspondiente al audio")

    try:
        repo.set_project_status(project_id, "processing")
        for media in repo.list_media(project_id):
            if not repo.list_scenes(project_id, media["id"]):
                progress(f"Detectando escenas de {media['filename']}", 0.05)
                process_media_scenes(project_id, media["id"])
        _ensure_transcripts(project_id, progress)
        for media in repo.list_media(project_id):
            transcript = repo.get_transcript(media["id"])
            if transcript:
                associate_transcript_with_scenes(project_id, media["id"], transcript)

        if script_id:
            progress("Usando el guion actual", 0.4)
            script = repo.get_script(script_id)
            if script is None or script["project_id"] != project_id:
                raise ValueError("Script not found for this project")
        else:
            progress("Generando guion", 0.4)
            script = run_generate_script(project_id, model=model)
        draft = ScriptDraft.model_validate(script["payload"])
        from ..core.jobs import remember_script
        remember_script(script['id'])
        video_mode=project.get('video_mode','narrated')
        if script['payload'].get('meta',{}).get('video_mode','narrated')!=video_mode:
            raise ValueError('El guion pertenece a otro objetivo. Genera o guarda un guion para el objetivo actual en Guion y voz.')
        if video_mode=='curiosities':
            validate_curiosity_narration(draft,project)

        if not all(draft.selections.get(str(segment.id)) for segment in draft.segments):
            _ensure_embeddings(project_id, progress)

        progress("Eligiendo escenas para el guion", 0.55)
        matches = match_script(
            project_id,
            draft,
            top_k=12,
            spoiler_cutoff=spoiler_cutoff if spoiler_cutoff is not None else 0.85,
        )
        match_by_segment = {match.segment_id: match for match in matches}
        selections = script["payload"].get("selections", {})
        updated_payload = {**script["payload"], **draft.model_dump()}
        updated_payload["matches"] = {
            str(match.segment_id): match.candidates[0].scene_id
            for match in matches if match.candidates
        }
        updated_payload['match_details'] = match_metadata(matches)
        repo.update_script(script["id"], updated_payload)

        if video_mode=='original':
            if narration_path:raise ValueError('El montaje original no utiliza narración importada. Retírala o cambia el objetivo.')
            from .original_audio_video import generate_original
            progress('Montando escenas con su audio original, sin generar voz',.65)
            result=generate_original(project_id,draft,matches,music,framing,progress,script_id=script['id'])
            progress('Video terminado',1)
            return {**result,'script_id':script['id']}

        progress("Generando narración", 0.65)
        clips: list[Clip] = []
        wavs: list[str] = []
        subtitle_lines: list[dict[str, Any]] = []
        cursor = 0.0
        continuous = None
        segment_lengths = None
        alignment_method = None
        selected_voice = voice or project['voice']
        if narration_path or selected_voice.startswith('qwen:'):
            import soundfile as sf
            if narration_path:
                source = Path(narration_path)
                source = source if source.is_absolute() else settings.root / source
                if not source.is_file():
                    raise ValueError('No se encuentra la narración importada')
                continuous = {'path': str(source), 'duration': sf.info(source).duration}
            else:
                progress('Generando una narración continua con tu voz; puede tardar varios minutos', .65)
                continuous = tts_service.synthesize('\n\n'.join(s.narration for s in draft.segments), voice=selected_voice)
            source = Path(continuous['path'])
            progress('Sincronizando el guion con la narración', .74)
            transcript = transcribe_media(source, sha256_file(source), language='es')
            segment_lengths, subtitle_lines, alignment_method = align_narration(draft.segments, transcript, float(continuous['duration']))
            if alignment_method == 'estimated':
                raise ValueError('No se pudo sincronizar suficientemente el audio con el guion. Revisa que el texto corresponda a la narración.')
            wavs.append(str(source))

        scene_plans={};used_scenes=set()
        from .clip_matching.scene_plan import plan_segment
        for segment_index, segment in enumerate(draft.segments):
            match = match_by_segment.get(segment.id)
            if match is None or not match.candidates:
                raise RuntimeError(f"No scene matched for segment {segment.id}")
            selected_id = selections.get(str(segment.id))
            scene = repo.get_scene(selected_id or match.candidates[0].scene_id)
            if scene is None or scene["project_id"] != project_id:
                raise RuntimeError(f"Scene data missing for segment {segment.id}")
            media = repo.get_media(scene["media_id"])
            if media is None:
                raise RuntimeError(f"Media data missing for segment {segment.id}")

            if continuous:
                duration = segment_lengths[segment_index]
            else:
                tts = tts_service.synthesize(segment.narration, voice=selected_voice)
                duration = float(tts["duration"])
                wavs.append(str(tts["path"]))

            segment_clips,plan=plan_segment(project_id,segment.id,match.candidates,duration,framing,selected_id,used_scenes)
            clips.extend(segment_clips);scene_plans[str(segment.id)]=plan

            if not continuous:
                subtitle_lines.extend(narration_chunks(segment.narration, cursor, duration))
            cursor += duration

        render_dir = settings.path("projects", project_id, "render")
        updated_payload['scene_plan']=scene_plans
        for key,plan in scene_plans.items():updated_payload['match_details'][key]['plan']=plan
        repo.update_script(script['id'],updated_payload)
        token = uuid.uuid4().hex[:8]
        narration_path = _concat_wavs(wavs, render_dir / f"narration_{token}.wav")
        write_srt(subtitle_lines, render_dir / f"subtitles_{token}.srt")
        from .output_format import dimensions
        width,height=dimensions(project.get('output_format','vertical'))
        ass_path = write_ass(subtitle_lines, render_dir / f"subtitles_{token}.ass", title=project["work_title"],width=width,height=height,font_size=round(72*height/1920),margin_v=round(300*height/1920))

        progress(f"Exportando video {project.get('output_format','vertical')}", 0.8)
        output = settings.path("output") / f"{project_id}_{token}.mp4"
        result = render_vertical(
            clips,
            output,
            narration=str(narration_path),
            music=music,
            subtitles=str(ass_path),width=width,height=height,
        )
        render = repo.save_render(project_id, result["path"])
        repo.set_project_status(project_id, "rendered")
        # An editor failure must never hide a successfully exported video.
        transfer_note='Video listo. Puedes llevar esta generación a Montaje para editar sus pistas.'
        held=sum(p['held_seconds'] for rows in scene_plans.values() for p in rows)
        if held:transfer_note+=f' Se prolongaron {held:.1f} s de últimos fotogramas para respetar los límites de las escenas; revisa esos planos en Montaje.'
        try:
            from .generation_montage import capture
            capture(project_id,render['id'],clips,narration_path,subtitle_lines,music,script['id'],updated_payload,project.get('output_format','vertical'))
        except Exception:
            logger.exception('No se pudo preparar la línea de tiempo del video generado')
            transfer_note='El video se exportó, pero no se pudo conservar su copia editable. Revisa los registros antes de generar de nuevo.'
        progress("Video terminado", 1.0)
        return {**result, "id": render["id"], "script_id": script["id"],
                'voice': selected_voice, 'narration_imported': imported_narration, 'alignment': alignment_method,'notes':transfer_note}
    except Exception:
        repo.set_project_status(project_id, "error")
        raise
