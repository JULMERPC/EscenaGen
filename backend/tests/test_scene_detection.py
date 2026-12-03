import subprocess

import pytest

pytest.importorskip("scenedetect")

from backend.services.scene_detection.detector import detect_scene_cuts


@pytest.fixture(scope="module")
def three_shot_video(tmp_path_factory):
    out = tmp_path_factory.mktemp("scenes") / "three_shots.mp4"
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
            "color=c=red:s=320x240:d=1:r=30",
            "-f",
            "lavfi",
            "-i",
            "color=c=green:s=320x240:d=1:r=30",
            "-f",
            "lavfi",
            "-i",
            "color=c=blue:s=320x240:d=1:r=30",
            "-filter_complex",
            "[0:v][1:v][2:v]concat=n=3:v=1:a=0[out]",
            "-map",
            "[out]",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(out),
        ],
        check=True,
        timeout=120,
    )
    return out


def test_detects_cuts_between_solid_colors(three_shot_video):
    cuts = detect_scene_cuts(three_shot_video, fps=30.0)
    assert len(cuts) >= 2
    assert cuts[0].start == pytest.approx(0.0, abs=0.2)
    assert cuts[-1].end == pytest.approx(3.0, abs=0.3)
    for cut in cuts:
        assert cut.duration > 0


def test_cache_returns_identical_result(three_shot_video):
    first = detect_scene_cuts(three_shot_video, fps=30.0)
    second = detect_scene_cuts(three_shot_video, fps=30.0)
    assert [(c.index, c.start, c.end) for c in first] == [(c.index, c.start, c.end) for c in second]
