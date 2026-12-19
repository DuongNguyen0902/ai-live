"""CPU integration tests: only the inference and broker publication boundaries are replaced."""

import shutil
import threading
from datetime import timedelta

import pytest

from backend.app import api as api_module
from backend.app.models import RenderJob, utcnow
from backend.app.services.jobs import cost_metrics, recover_stale, transition
from backend.app.services.media import MediaError, padded_duration, prepare_inputs, probe
from engines.latentsync.adapter import RenderCancelled
from worker import worker


class SyntheticInferenceForTestsOnly:
    def __init__(self, cancel=False, fail=False):
        self.calls = []
        self.cancel = cancel
        self.fail = fail

    def generate(self, request, tick, cancelled):
        self.calls.append(request["config"].preset)
        if self.fail:
            raise RuntimeError("CUDA out of memory; test boundary")
        if self.cancel:
            raise RenderCancelled("Cancelled at test inference boundary")
        # This is synthetic media, not AI output. The production adapter is never substituted outside tests.
        shutil.copyfile(request["video"], request["output"])
        tick({"used_mb": 2048, "utilization": 85, "temperature": 65})
        return {"inference_seconds": 3.0, "peak_vram_mb": 2048, "log": "TEST-ONLY inference boundary"}


def enqueue(uploaded, monkeypatch, **overrides):
    video, audio, client, sessions, folder = uploaded
    monkeypatch.setattr(api_module, "system_gpu", lambda db: {"render_ready": True})
    monkeypatch.setattr(api_module, "dispatch", lambda db, jobs: None)
    monkeypatch.setattr(worker, "checkpoint_health", lambda root: {"ready": True})  # test-only model boundary
    response = client.post(
        "/api/v1/renders",
        json={"video_id": video["id"], "audio_id": audio["id"], "rights_confirmed": True, **overrides},
    )
    assert response.status_code == 202, response.text
    return response.json()


def test_full_cpu_pipeline_preserves_last_audio_samples(uploaded, monkeypatch):
    created = enqueue(uploaded, monkeypatch)
    fake = SyntheticInferenceForTestsOnly()
    monkeypatch.setattr(worker, "engine", fake)
    worker.execute_job(created["id"], threading.Event())
    video, audio, client, sessions, folder = uploaded
    job = client.get("/api/v1/renders/" + created["id"]).json()
    assert job["state"] == "COMPLETED", job
    assert abs(job["output"]["metadata"]["duration"] - 1.1) < 0.15
    assert job["output"]["metadata"]["has_audio"]
    assert job["cost"]["estimated_gpu_usd"] == pytest.approx(3 / 3600 * 0.5)
    assert job["cost"]["real_time_factor"] == pytest.approx(3 / job["output"]["metadata"]["duration"])
    assert client.get(job["output"]["url"]).status_code == 200
    assert (
        client.get(job["output"]["download_url"] + "?download=true")
        .headers["content-disposition"]
        .startswith("attachment")
    )
    assert len(fake.calls) == 1
    # Redelivery cannot execute a completed job twice.
    worker.execute_job(created["id"], threading.Event())
    assert len(fake.calls) == 1
    assert client.delete("/api/v1/assets/" + video["id"]).status_code == 409
    review = {
        k: 8
        for k in [
            "vietnamese_lipsync",
            "mouth_naturalness",
            "teeth_quality",
            "identity",
            "temporal_consistency",
            "preservation",
            "overall",
        ]
    }
    assert (
        client.post("/api/v1/quality/review", json={"job_id": job["id"], "scores": review}).status_code == 201
    )
    assert client.get("/api/v1/quality/" + job["id"]).json()["reviews"][0]["scores"] == review
    assert client.delete("/api/v1/renders/" + job["id"]).status_code == 204
    assert client.get("/api/v1/renders/" + job["id"]).status_code == 404


def test_cancel_queued_and_active_jobs(uploaded, monkeypatch):
    job = enqueue(uploaded, monkeypatch)
    client = uploaded[2]
    assert client.post("/api/v1/renders/" + job["id"] + "/cancel").json()["state"] == "CANCELLED"
    assert client.post("/api/v1/renders/" + job["id"] + "/cancel").status_code == 409
    job = enqueue(uploaded, monkeypatch)
    monkeypatch.setattr(worker, "engine", SyntheticInferenceForTestsOnly(cancel=True))
    worker.execute_job(job["id"], threading.Event())
    assert client.get("/api/v1/renders/" + job["id"]).json()["state"] == "CANCELLED"


def test_failure_cleanup_and_next_job_recovery(uploaded, monkeypatch):
    first = enqueue(uploaded, monkeypatch)
    monkeypatch.setattr(worker, "engine", SyntheticInferenceForTestsOnly(fail=True))
    worker.execute_job(first["id"], threading.Event())
    client = uploaded[2]
    assert client.get("/api/v1/renders/" + first["id"]).json()["state"] == "FAILED"
    second = enqueue(uploaded, monkeypatch)
    monkeypatch.setattr(worker, "engine", SyntheticInferenceForTestsOnly())
    worker.execute_job(second["id"], threading.Event())
    assert client.get("/api/v1/renders/" + second["id"]).json()["state"] == "COMPLETED"


def test_benchmark_profiles_are_distinct_and_exports_honest(uploaded, monkeypatch):
    enqueue(uploaded, monkeypatch)  # installs the isolated broker/GPU boundary overrides
    video, audio, client, _, _ = uploaded
    result = client.post(
        "/api/v1/benchmarks",
        json={
            "video_id": video["id"],
            "audio_id": audio["id"],
            "rights_confirmed": True,
            "presets": ["Quality", "Lip-Sync Priority"],
        },
    )
    assert result.status_code == 202, result.text
    data = result.json()
    assert [j["config"]["guidance"] for j in data["jobs"]] == [1.5, 2.0]
    fake = SyntheticInferenceForTestsOnly()
    monkeypatch.setattr(worker, "engine", fake)
    for job in data["jobs"]:
        worker.execute_job(job["id"], threading.Event())
    assert fake.calls == ["Quality", "Lip-Sync Priority"]
    details = client.get("/api/v1/benchmarks/" + data["id"]).json()
    assert details["state"] == "COMPLETED"
    exported = client.get("/api/v1/benchmarks/" + data["id"] + "/export?format=json").json()
    assert all(j["output"]["technical"]["syncnet"]["confidence"] is None for j in exported["jobs"])
    csv = client.get("/api/v1/benchmarks/" + data["id"] + "/export?format=csv")
    assert csv.status_code == 200 and "Lip-Sync Priority" in csv.text and "N/A" in csv.text


def test_state_machine_and_restart_recovery(uploaded, monkeypatch):
    job = enqueue(uploaded, monkeypatch)
    with uploaded[3]() as db:
        with pytest.raises(ValueError):
            transition(db, job["id"], "COMPLETED")
        transition(db, job["id"], "VALIDATING")
        with pytest.raises(ValueError):
            transition(db, job["id"], "QUEUED")
        row = db.get(RenderJob, job["id"])
        row.heartbeat_at = utcnow() - timedelta(minutes=5)
        db.commit()
        recover_stale(db, max_age=60)
        db.refresh(row)
        assert row.state == "INTERRUPTED"
        with pytest.raises(ValueError):
            transition(db, job["id"], "RENDERING")


def test_duration_mismatch_requires_explicit_loop(context, media_files, tmp_path):
    from backend.app.services.media import ffmpeg

    video, _ = media_files
    audio = tmp_path / "long.wav"
    ffmpeg("-f", "lavfi", "-i", "sine=frequency=330:duration=3.7", "-ar", "16000", audio)
    work = tmp_path / "work"
    work.mkdir()
    with pytest.raises(MediaError):
        prepare_inputs(video, audio, work, "reject")
    av, aa, duration, looped = prepare_inputs(video, audio, work, "loop")
    assert looped and duration == pytest.approx(3.7)
    assert probe(av)["duration"] >= 3.7
    assert probe(aa)["duration"] >= 3.7
    assert padded_duration(1.1) > 1.1


def test_cost_missing_data_is_na():
    assert cost_metrics(None, 30, 0.5)["estimated_gpu_usd"] is None
    assert cost_metrics(600, 60, 0.5)["estimated_gpu_usd"] == pytest.approx(1 / 12)
    assert cost_metrics(600, 60, 0.5)["real_time_factor"] == 10
    assert cost_metrics(0, 30, 0)["estimated_gpu_usd"] == 0
