import subprocess

import pytest

from backend.services.media_probe import probe_media, sha256_file


@pytest.fixture(scope="module")
def sample_video(tmp_path_factory):
    out = tmp_path_factory.mktemp("media") / "sample.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x240:rate=30:duration=2",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=2",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(out),
        ],
        check=True,
        timeout=120,
    )
    return out


def test_probe_reads_video_metadata(sample_video):
    info = probe_media(sample_video)
    assert info["width"] == 320
    assert info["height"] == 240
    assert info["video_codec"] == "h264"
    assert info["audio_codec"] == "aac"
    assert info["audio_streams"] == 1
    assert info["fps"] == pytest.approx(30.0, abs=0.1)
    assert info["duration"] == pytest.approx(2.0, abs=0.2)


def test_sha256_is_stable(sample_video):
    first = sha256_file(sample_video)
    second = sha256_file(sample_video)
    assert first == second
    assert len(first) == 64
