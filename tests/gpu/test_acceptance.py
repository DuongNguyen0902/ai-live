"""Opt-in tests, never substitutes inference. Input paths must contain authorized face/voice media."""

import os
from pathlib import Path

import httpx
import pytest

from backend.app.services.media import ffmpeg, probe
from scripts.acceptance import run, upload, verify, wait

pytestmark = [
    pytest.mark.gpu,
    pytest.mark.skipif(
        not os.environ.get("STUDIO_GPU_VIDEO") or not os.environ.get("STUDIO_GPU_AUDIO"),
        reason="Real GPU and authorized test inputs not supplied",
    ),
]
BASE = os.environ.get("STUDIO_API_BASE", "http://localhost:8000/api/v1")


@pytest.fixture(scope="module")
def authorized_inputs():
    video, audio = Path(os.environ["STUDIO_GPU_VIDEO"]), Path(os.environ["STUDIO_GPU_AUDIO"])
    assert video.is_file() and audio.is_file()
    return video, audio


def test_cuda_checkpoint_and_version_readiness():
    with httpx.Client(base_url=BASE, timeout=30) as client:
        response = client.get("/readiness")
        response.raise_for_status()
        data = response.json()
        assert data["render_ready"]
        assert data["gpu"]["cuda_available"] and data["gpu"]["available"]
        assert data["model"]["version"] == "1.5" and data["model"]["ready"]
        assert data["model"]["face_resolution"] == 256


@pytest.mark.parametrize("duration", [5, 30])
def test_genuine_5_and_30_second_renders(duration, authorized_inputs, tmp_path):
    video, audio = authorized_inputs
    if min(probe(video)["duration"], probe(audio)["duration"]) < duration:
        pytest.skip(f"Inputs must be at least {duration} seconds for this acceptance gate")
    v, a = tmp_path / "authorized.mp4", tmp_path / "authorized.wav"
    ffmpeg("-i", video, "-t", duration, "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", v)
    ffmpeg("-i", audio, "-t", duration, "-ar", "16000", "-ac", "1", a)
    result = run(v, a, BASE)
    assert result["output"]["technical"]["source_face_precheck"] is not None


def test_sequential_gpu_queue(authorized_inputs, tmp_path):
    video, audio = authorized_inputs
    v, a = tmp_path / "authorized.mp4", tmp_path / "authorized.wav"
    ffmpeg("-i", video, "-t", "5", "-an", "-c:v", "libx264", v)
    ffmpeg("-i", audio, "-t", "5", "-ar", "16000", "-ac", "1", a)
    with httpx.Client(base_url=BASE, timeout=60) as client:
        vm, am = upload(client, v, "video"), upload(client, a, "audio")
        jobs = []
        for preset in ["Quality", "Lip-Sync Priority"]:
            response = client.post(
                "/renders",
                json={"video_id": vm["id"], "audio_id": am["id"], "rights_confirmed": True, "preset": preset},
            )
            response.raise_for_status()
            jobs.append(response.json())
        first = verify(client, wait(client, jobs[0]["id"]), am["metadata"]["duration"])
        second = verify(client, wait(client, jobs[1]["id"]), am["metadata"]["duration"])
        assert first["finished_at"] <= second["started_at"]
