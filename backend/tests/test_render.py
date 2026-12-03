import json
import subprocess

import pytest

from backend.core.config import settings
from backend.services.rendering.ffmpeg_renderer import Clip, render_vertical
from backend.services.subtitles.generator import group_words, write_ass


def _make_clip(path, color: str, seconds: float, size: str = "640x360") -> str:
    subprocess.run(
        [
            settings.ffmpeg_bin,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c={color}:s={size}:d={seconds}:r=30",
            "-pix_fmt",
            "yuv420p",
            "-c:v",
            "libx264",
            str(path),
        ],
        check=True,
        timeout=120,
    )
    return str(path)


def _probe(path) -> dict:
    out = subprocess.run(
        [
            settings.ffprobe_bin,
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,width,height:format=duration",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    return json.loads(out.stdout)


def test_group_words_respects_length():
    words = [
        {"word": "Un", "start": 0.0, "end": 0.2},
        {"word": "mundo", "start": 0.2, "end": 0.5},
        {"word": "roto", "start": 0.5, "end": 0.8},
        {"word": "espera", "start": 0.8, "end": 1.1},
    ]
    chunks = group_words(words, max_chars=10)
    assert len(chunks) >= 2
    assert chunks[0]["start"] == 0.0
    assert all(chunk["end"] >= chunk["start"] for chunk in chunks)


def test_write_ass_has_vertical_timeline(tmp_path):
    path = write_ass(
        [{"start": 0.0, "end": 2.0, "text": "Una ciudad sin luz"}],
        tmp_path / "subs.ass",
    )
    content = path.read_text(encoding="utf-8")
    assert "PlayResY: 1920" in content
    assert "Dialogue: 0,0:00:00.00,0:00:02.00,Default,,0,0,0,,Una ciudad sin luz" in content


def test_render_vertical_produces_1080x1920(tmp_path):
    source = _make_clip(tmp_path / "src.mp4", "red", 2.0)
    output = tmp_path / "out.mp4"
    result = render_vertical(
        [Clip(source, 0.0, 1.0), Clip(source, 0.5, 1.5)],
        output,
        codec="libx264",
    )
    assert result["width"] == 1080
    assert result["height"] == 1920
    info = _probe(output)
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    assert video["width"] == 1080 and video["height"] == 1920
    assert 1.8 <= float(info["format"]["duration"]) <= 2.6


@pytest.mark.parametrize("codec", ["h264_nvenc"])
def test_render_with_nvenc(tmp_path, codec):
    source = _make_clip(tmp_path / "src.mp4", "blue", 1.5)
    output = tmp_path / "out_nvenc.mp4"
    result = render_vertical([Clip(source, 0.0, 1.0)], output, codec=codec)
    assert output.exists() and output.stat().st_size > 1000
    assert result["codec"] in {"h264_nvenc", "libx264"}


def test_render_with_narration_and_subtitles(tmp_path):
    source = _make_clip(tmp_path / "src.mp4", "green", 2.0)
    narration = tmp_path / "voice.wav"
    subprocess.run(
        [
            settings.ffmpeg_bin,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=2",
            "-c:a",
            "pcm_s16le",
            str(narration),
        ],
        check=True,
        timeout=60,
    )
    subs = write_ass([{"start": 0.0, "end": 2.0, "text": "Prueba de subtitulo"}], tmp_path / "subs.ass")
    output = tmp_path / "final.mp4"
    render_vertical(
        [Clip(source, 0.0, 1.0), Clip(source, 0.5, 1.5)],
        output,
        narration=str(narration),
        subtitles=str(subs),
        codec="libx264",
    )
    info = _probe(output)
    kinds = {stream["codec_type"] for stream in info["streams"]}
    assert kinds == {"video", "audio"}
    assert 1.8 <= float(info["format"]["duration"]) <= 2.8
