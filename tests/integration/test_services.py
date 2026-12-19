"""Opt-in real PostgreSQL + Redis + CPU Celery worker test. Use a fresh disposable database."""

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.app.api import worker_status
from backend.app.db import SessionLocal
from backend.app.main import app
from backend.app.models import MediaAsset, RenderConfig, RenderJob, RenderOutput
from worker.worker import render_task

pytestmark = pytest.mark.skipif(
    os.environ.get("STUDIO_SERVICE_TESTS") != "1", reason="Real service tests opt in"
)


def test_migrations_worker_heartbeat_and_real_broker_rejection(tmp_path):
    assert os.environ.get("CPU_ONLY", "true") == "true"
    assert "test" in os.environ["DATABASE_URL"], "Only run against a disposable test database"
    root = Path(__file__).resolve().parents[2]
    subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "backend/alembic.ini", "upgrade", "head"],
        cwd=root,
        check=True,
    )
    worker_log = tmp_path / "worker.log"
    with worker_log.open("w") as log:
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "celery",
                "-A",
                "worker.worker:celery",
                "worker",
                "--pool=solo",
                "--concurrency=1",
                "--queues=gpu",
                "--loglevel=WARNING",
            ],
            cwd=root,
            stdout=log,
            stderr=log,
        )
        try:
            deadline = time.monotonic() + 45
            while time.monotonic() < deadline:
                with SessionLocal() as db:
                    if worker_status(db)["online"]:
                        break
                if process.poll() is not None:
                    pytest.fail(worker_log.read_text())
                time.sleep(0.5)
            else:
                pytest.fail("Worker heartbeat missing: " + worker_log.read_text())
            with TestClient(app) as client:
                readiness = client.get("/api/v1/readiness").json()
                assert readiness["database"] and readiness["redis"] and readiness["worker"]
                assert not readiness["render_ready"]
            with SessionLocal() as db:
                video = MediaAsset(
                    kind="video",
                    name="synthetic.mp4",
                    path="test/synthetic.mp4",
                    size_bytes=0,
                    metadata_json={"duration": 1},
                    rights_confirmed=True,
                )
                audio = MediaAsset(
                    kind="audio",
                    name="synthetic.wav",
                    path="test/synthetic.wav",
                    size_bytes=0,
                    metadata_json={"duration": 1},
                    rights_confirmed=True,
                )
                cfg = RenderConfig(
                    preset="Quality",
                    steps=30,
                    guidance=1.5,
                    seed=1247,
                    hourly_price=0.5,
                    output_preset="Original",
                    duration_strategy="reject",
                    ai_label=False,
                )
                db.add_all([video, audio, cfg])
                db.flush()
                job = RenderJob(
                    name="CPU real broker rejection", video_id=video.id, audio_id=audio.id, config_id=cfg.id
                )
                db.add(job)
                db.commit()
                job_id = job.id
            result = render_task.apply_async(args=[job_id], queue="gpu")
            result.get(timeout=30)
            with SessionLocal() as db:
                job = db.get(RenderJob, job_id)
                assert job.state == "FAILED"
                assert "not ready" in job.error
                assert db.scalar(select(RenderOutput).where(RenderOutput.job_id == job_id)) is None
        finally:
            process.terminate()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
