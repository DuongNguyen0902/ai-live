"""Real GPU acceptance client. Supplying paths confirms rights to use the supplied media."""

import argparse
import json
import os
import tempfile
import time
from pathlib import Path

import httpx

from backend.app.services.media import decode_check, probe


def upload(client, path, kind):
    with path.open("rb") as file:
        response = client.post(
            f"/assets/{kind}",
            files={"file": (path.name, file)},
            data={"rights_confirmed": "true"},
            timeout=240,
        )
    response.raise_for_status()
    return response.json()


def wait(client, id, timeout=7200):
    start = time.monotonic()
    while time.monotonic() - start < timeout:
        response = client.get("/renders/" + id)
        response.raise_for_status()
        job = response.json()
        if job["state"] in {"FAILED", "INTERRUPTED", "CANCELLED"}:
            raise RuntimeError(json.dumps(job, ensure_ascii=False))
        if job["state"] == "COMPLETED":
            return job
        print(job["state"], flush=True)
        time.sleep(5)
    raise TimeoutError("GPU acceptance render timed out")


def verify(client, job, expected_duration):
    assert job["inference_seconds"] > 0
    assert job["peak_vram_mb"] > 0
    assert job["cost"]["estimated_gpu_usd"] is not None
    url = job["output"]["download_url"].removeprefix("/api/v1")
    response = client.get(url, params={"download": "true"}, timeout=120)
    response.raise_for_status()
    with tempfile.TemporaryDirectory(prefix="studio-gpu-acceptance-") as folder:
        path = Path(folder) / "result.mp4"
        path.write_bytes(response.content)
        decode_check(path)
        meta = probe(path)
        assert meta["has_audio"] and meta["has_video"]
        assert abs(meta["duration"] - expected_duration) < 0.15
        assert meta["fps"] == 25 and meta["video_codec"] == "h264" and meta["pixel_format"] == "yuv420p"
    return job


def run(video_path, audio_path, base_url):
    with httpx.Client(base_url=base_url, timeout=30) as client:
        health = client.get("/readiness").json()
        if not health["render_ready"]:
            raise RuntimeError("Real GPU/worker/model are not ready. No inference was executed.")
        video = upload(client, video_path, "video")
        audio = upload(client, audio_path, "audio")
        body = {
            "video_id": video["id"],
            "audio_id": audio["id"],
            "rights_confirmed": True,
            "preset": "Quality",
            "name": "GPU acceptance · genuine LatentSync 1.6",
        }
        response = client.post("/renders", json=body)
        response.raise_for_status()
        job = verify(client, wait(client, response.json()["id"]), audio["metadata"]["duration"])
        print(
            json.dumps(
                {
                    "GPU_ACCEPTANCE": "PASSED",
                    "job_id": job["id"],
                    "cost": job["cost"],
                    "inference_seconds": job["inference_seconds"],
                    "peak_vram_mb": job["peak_vram_mb"],
                },
                indent=2,
            )
        )
        return job


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("audio", type=Path)
    args = parser.parse_args()
    run(args.video, args.audio, os.environ.get("STUDIO_API_BASE", "http://localhost:8000/api/v1"))
