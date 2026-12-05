import logging
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ...core.config import settings

logger = logging.getLogger("ai-recap.render")


class RenderError(RuntimeError):
    pass


@dataclass
class Clip:
    path: str
    start: float
    end: float
    mode: str = "cover"
    duration: float | None = None
    scale: float = 1
    position_x: float = 0
    position_y: float = 0
    crop_top: float = 0
    crop_bottom: float = 0
    crop_left: float = 0
    crop_right: float = 0


def _run(cmd: list[str], timeout: int = 900) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise RenderError(proc.stderr.strip()[-800:] or "ffmpeg failed")


def _video_args(codec: str) -> list[str]:
    if codec == "h264_nvenc":
        return ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "23", "-pix_fmt", "yuv420p"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p"]


def _segment_filter(width: int, height: int, fps: int, mode: str, scale=1, position_x=0, position_y=0) -> str:
    background=f'boxblur={max(1,min(24,min(width,height)//8))}:2' if mode=='blur' else 'drawbox=color=black:t=fill'
    fit='decrease' if mode=='blur' else 'increase'
    return (f'split=2[bg][fg];[bg]scale={width}:{height}:force_original_aspect_ratio=increase,'
            f'crop={width}:{height},{background}[canvas];'
            f"[fg]scale={width}:{height}:force_original_aspect_ratio={fit},"
            f"scale=w='max(2,trunc(iw*{scale}/2)*2)':h='max(2,trunc(ih*{scale}/2)*2)'[fit];"
            f'[canvas][fit]overlay=x=(W-w)/2+W*{position_x}/200:y=(H-h)/2+H*{position_y}/200,'
            f'fps={fps},setsar=1')


def _render_segment(
    clip: Clip,
    out_path: Path,
    width: int,
    height: int,
    fps: int,
    codec: str,
) -> None:
    source_duration = max(0.1, clip.end - clip.start)
    duration = clip.duration or source_duration
    from ..video_framing import content_rect, crop_filter, manual_bounds
    border_crop = crop_filter(manual_bounds(content_rect(clip.path),clip.crop_top,clip.crop_bottom,clip.crop_left,clip.crop_right))
    cmd = [
        settings.ffmpeg_bin,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-ss",
        f"{clip.start:.3f}",
        "-t",
        f"{source_duration:.3f}",
        "-i",
        clip.path,
        "-an",
        "-vf",
        border_crop + _segment_filter(width, height, fps, clip.mode,clip.scale,clip.position_x,clip.position_y)
        + f",tpad=stop_mode=clone:stop_duration={max(0, duration-source_duration):.6f}",
        "-t",
        f"{duration:.6f}",
        *_video_args(codec),
        "-r",
        str(fps),
        str(out_path),
    ]
    _run(cmd)


def _concat(segments: list[Path], out_path: Path, workdir: Path) -> None:
    list_file = workdir / "concat.txt"
    list_file.write_text(
        "\n".join(f"file '{segment.as_posix()}'" for segment in segments) + "\n",
        encoding="utf-8",
    )
    _run(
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
        ]
    )


def _build_audio(
    video_path: Path,
    out_path: Path,
    *,
    narration: str | None,
    music: str | None,
    normalize_narration: bool = True,
) -> None:
    if narration and music:
        filter_complex = (
            "[1:a]loudnorm=I=-16:TP=-1.5:LRA=11,asplit=2[nar][side];"
            "[2:a]volume=0.22[mus];"
            "[mus][side]sidechaincompress=threshold=0.025:ratio=6:attack=15:release=350[duck];"
            "[nar][duck]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
        )
        cmd = [
            settings.ffmpeg_bin,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(video_path),
            "-i",
            narration,
            "-stream_loop",
            "-1",
            "-i",
            music,
            "-filter_complex",
            filter_complex,
            "-map",
            "0:v",
            "-map",
            "[aout]",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            str(out_path),
        ]
    elif narration:
        cmd = [
            settings.ffmpeg_bin,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(video_path),
            "-i",
            narration,
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-af",
            "loudnorm=I=-16:TP=-1.5:LRA=11" if normalize_narration else "anull",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            str(out_path),
        ]
    elif music:
        cmd = [
            settings.ffmpeg_bin,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(video_path),
            "-stream_loop",
            "-1",
            "-i",
            music,
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-af",
            "volume=0.22",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            str(out_path),
        ]
    else:
        shutil.copyfile(video_path, out_path)
        return
    _run(cmd)


def _burn_subtitles(
    video_path: Path,
    audio_present: bool,
    out_path: Path,
    *,
    subtitles: str,
    width: int,
    height: int,
    fps: int,
    codec: str,
) -> str:
    subtitle_path = Path(subtitles).resolve()
    vf = f"ass={subtitle_path.name}"
    base = [
        settings.ffmpeg_bin,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(video_path),
        "-vf",
        vf,
        *_video_args(codec),
        "-r",
        str(fps),
    ]
    if audio_present:
        base += ["-c:a", "copy"]
    else:
        base += ["-an"]
    base.append(str(out_path))
    proc = subprocess.run(base, capture_output=True, text=True, timeout=1800, cwd=str(subtitle_path.parent))
    if proc.returncode == 0:
        return codec
    if codec != "libx264":
        logger.warning("NVENC subtitle burn failed, retrying libx264: %s", proc.stderr[-300:])
        base = [
            settings.ffmpeg_bin,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(video_path),
            "-vf",
            vf,
            *_video_args("libx264"),
            "-r",
            str(fps),
        ]
        if audio_present:
            base += ["-c:a", "copy"]
        base.append(str(out_path))
        proc = subprocess.run(base, capture_output=True, text=True, timeout=1800, cwd=str(subtitle_path.parent))
        if proc.returncode == 0:
            return "libx264"
    raise RenderError(proc.stderr.strip()[-800:] or "subtitle burn failed")


def render_vertical(
    clips: list[Clip],
    output: str | Path,
    *,
    narration: str | None = None,
    music: str | None = None,
    subtitles: str | None = None,
    width: int | None = None,
    height: int | None = None,
    fps: int | None = None,
    codec: str | None = None,
    normalize_narration: bool = True,
) -> dict[str, Any]:
    if not clips:
        raise RenderError("No clips to render")

    width = width or settings.render_width
    height = height or settings.render_height
    fps = fps or settings.render_fps
    codec = codec or settings.render_codec

    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="recap-render-", dir=settings.path("cache", "render-temp")) as tmp:
        workdir = Path(tmp)
        segments: list[Path] = []
        for index, clip in enumerate(clips):
            segment_path = workdir / f"seg_{index:03d}.mp4"
            try:
                _render_segment(clip, segment_path, width, height, fps, codec)
            except RenderError:
                if codec == "libx264":
                    raise
                logger.warning("Segment render failed with %s, retrying libx264", codec)
                codec = "libx264"
                _render_segment(clip, segment_path, width, height, fps, codec)
            segments.append(segment_path)

        silent_video = workdir / "video_only.mp4"
        _concat(segments, silent_video, workdir)

        with_audio = workdir / "with_audio.mp4"
        _build_audio(silent_video, with_audio, narration=narration, music=music, normalize_narration=normalize_narration)
        has_audio = bool(narration or music)

        if subtitles:
            final_path = workdir / "final.mp4"
            codec = _burn_subtitles(
                with_audio,
                has_audio,
                final_path,
                subtitles=subtitles,
                width=width,
                height=height,
                fps=fps,
                codec=codec,
            )
        else:
            final_path = with_audio

        shutil.copyfile(final_path, output)

    duration = 0.0
    try:
        probe = subprocess.run(
            [
                settings.ffprobe_bin,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(output),
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
        duration = float(probe.stdout.strip() or 0)
    except (ValueError, subprocess.SubprocessError):
        pass

    return {
        "path": str(output),
        "duration": round(duration, 3),
        "width": width,
        "height": height,
        "fps": fps,
        "codec": codec,
    }
