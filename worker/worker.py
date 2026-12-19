import logging
import shutil
import threading
import time
from uuid import UUID

from celery import Celery
from celery.signals import worker_ready, worker_shutdown
from redis import Redis
from sqlalchemy import delete, select, update

from backend.app.config import settings, stored_path
from backend.app.db import SessionLocal
from backend.app.models import (
    AppSetting,
    BenchmarkResult,
    GpuSnapshot,
    MediaAsset,
    ModelRegistry,
    RenderConfig,
    RenderJob,
    RenderOutput,
    utcnow,
)
from backend.app.services import media
from backend.app.services.gpu import telemetry
from backend.app.services.jobs import TERMINAL, append_log, cost_metrics, recover_stale, transition
from engines.latentsync.adapter import LatentSync16Engine, RenderCancelled
from engines.latentsync.config import checkpoint_health, manifest

logger = logging.getLogger("studio.worker")
celery = Celery("studio", broker=settings.redis_url, backend=settings.redis_url)
celery.conf.update(
    task_default_queue="gpu",
    worker_prefetch_multiplier=1,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    broker_connection_retry_on_startup=True,
    broker_transport_options={"visibility_timeout": settings.render_timeout_seconds + 600},
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    result_expires=3600,
    worker_concurrency=1,
)
engine = LatentSync16Engine()
engine_ready = False
model_error = None
stop_monitor = threading.Event()


def heartbeat():
    tick = 0
    while not stop_monitor.is_set():
        try:
            gpu = telemetry(check_torch=True)
            with SessionLocal() as db:
                value = {
                    "timestamp": time.time(),
                    "gpu": gpu,
                    "model_ready": engine_ready and checkpoint_health(settings.checkpoint_root)["ready"],
                    "model_error": model_error,
                }
                row = db.get(AppSetting, "worker_health")
                if row:
                    row.value = value
                else:
                    db.add(AppSetting(key="worker_health", value=value))
                db.add(GpuSnapshot(telemetry=gpu))
                db.commit()
                recover_stale(db, max_age=settings.worker_stale_seconds + 30)
                if tick % 120 == 0:
                    # Bound idle telemetry retention. Per-render snapshots remain with their jobs.
                    latest = list(
                        db.scalars(
                            select(GpuSnapshot.id)
                            .where(GpuSnapshot.job_id.is_(None))
                            .order_by(GpuSnapshot.created_at.desc())
                            .offset(720)
                        )
                    )
                    if latest:
                        db.execute(delete(GpuSnapshot).where(GpuSnapshot.id.in_(latest)))
                        db.commit()
            tick += 1
        except Exception:
            logger.exception("Worker health update failed")
        stop_monitor.wait(5)


@worker_ready.connect
def startup(**kwargs):
    global engine_ready, model_error
    if not settings.cpu_only:
        try:
            engine.prepare()
            engine_ready = engine.health_check()["ready"]
        except Exception as exc:
            model_error = str(exc)
            logger.error("Model is unavailable: %s", model_error)
    else:
        model_error = "CPU development mode; GPU rendering disabled"
    with SessionLocal() as db:
        row = db.scalar(select(ModelRegistry).where(ModelRegistry.name == "LatentSync"))
        if not row:
            db.add(ModelRegistry(name="LatentSync", version="1.6", manifest=manifest()))
        else:
            row.version = manifest()["version"]
            row.manifest = manifest()
        db.commit()
        recover_stale(db, max_age=settings.worker_stale_seconds + 30)
        # Redeliver queued records after a crash between DB commit and broker publish.
        for job in db.scalars(select(RenderJob).where(RenderJob.state == "QUEUED")):
            render_task.apply_async(args=[job.id], task_id=job.id, queue="gpu")
    threading.Thread(target=heartbeat, daemon=True).start()


@worker_shutdown.connect
def shutdown(**kwargs):
    stop_monitor.set()


@celery.task(name="studio.render", bind=True)
def render_task(self, job_id):
    UUID(job_id)
    if not engine_ready:
        with SessionLocal() as db:
            job = db.get(RenderJob, job_id)
            if job and job.state == "QUEUED":
                transition(db, job_id, "FAILED", error="GPU/model is not ready; run doctor.sh")
        return
    redis = Redis.from_url(settings.redis_url)
    lock = redis.lock("studio:gpu:0", timeout=30, thread_local=False)
    if not lock.acquire(blocking=False):
        raise self.retry(countdown=10, max_retries=None)
    lost_lease, done = threading.Event(), threading.Event()

    def renew():
        while not done.wait(5):
            try:
                lock.extend(30, replace_ttl=True)
            except Exception:
                lost_lease.set()
                return

    threading.Thread(target=renew, daemon=True).start()
    try:
        execute_job(job_id, lost_lease)
    finally:
        done.set()
        try:
            lock.release()
        except Exception:
            logger.warning("GPU lock lease already released")


def execute_job(job_id, lost_lease):
    work = settings.storage_root.resolve() / "temp" / job_id
    output_dir = settings.storage_root.resolve() / "outputs" / job_id
    last_sample = [0.0]
    completed = False
    with SessionLocal() as db:
        job = db.get(RenderJob, job_id)
        if not job or job.state != "QUEUED":
            return
        # Atomically claim duplicate broker deliveries.
        claim = db.execute(
            update(RenderJob)
            .where(RenderJob.id == job_id, RenderJob.state == "QUEUED", RenderJob.cancel_requested.is_(False))
            .values(state="VALIDATING", started_at=utcnow(), heartbeat_at=utcnow())
        )
        db.commit()
        if claim.rowcount != 1:
            return
        db.refresh(job)
        cfg = db.get(RenderConfig, job.config_id)

        def cancelled():
            db.refresh(job)
            return job.cancel_requested or lost_lease.is_set() or job.state in TERMINAL

        def check_cancel():
            if cancelled():
                raise RenderCancelled("GPU lease lost" if lost_lease.is_set() else "Cancelled by operator")

        def stage(name):
            check_cancel()
            transition(db, job_id, name)
            append_log(db, job_id, name)

        def tick(gpu):
            if time.monotonic() - last_sample[0] < 3:
                return
            last_sample[0] = time.monotonic()
            db.refresh(job)
            job.heartbeat_at = utcnow()
            db.add(GpuSnapshot(job_id=job_id, telemetry=gpu))
            db.commit()

        # Preprocessing also needs a heartbeat while ffmpeg runs.
        def job_heartbeat():
            while not heartbeat_done.wait(5):
                try:
                    with SessionLocal() as heartbeat_db:
                        heartbeat_db.execute(
                            update(RenderJob)
                            .where(RenderJob.id == job_id, ~RenderJob.state.in_(TERMINAL))
                            .values(heartbeat_at=utcnow())
                        )
                        heartbeat_db.commit()
                except Exception:
                    logger.exception("Job heartbeat failure")

        heartbeat_done = threading.Event()
        threading.Thread(target=job_heartbeat, daemon=True).start()
        try:
            check_cancel()
            media.ensure_disk()
            video, audio = db.get(MediaAsset, job.video_id), db.get(MediaAsset, job.audio_id)
            work.mkdir(parents=True, exist_ok=False)
            output_dir.mkdir(parents=True, exist_ok=True)
            append_log(db, job_id, "LatentSync 1.6 · native face 512px · real inference only")
            stage("PREPROCESSING")
            av, aa, duration, looped = media.prepare_inputs(
                stored_path(video.path), stored_path(audio.path), work, cfg.duration_strategy
            )
            if looped:
                append_log(db, job_id, "WARNING: reference video was looped by explicit operator choice")
            stage("LOADING_MODEL")
            if not checkpoint_health(settings.checkpoint_root)["ready"]:
                raise RuntimeError("Checkpoint files changed after verification; rerun download_models.sh")
            stage("RENDERING")
            result = engine.generate(
                {"work": work, "video": av, "audio": aa, "output": work / "generated.mp4", "config": cfg},
                tick,
                cancelled,
            )
            append_log(db, job_id, result["log"])
            db.refresh(job)
            job.inference_seconds = result["inference_seconds"]
            job.peak_vram_mb = result["peak_vram_mb"]
            db.commit()
            stage("POSTPROCESSING")
            path = output_dir / "result.mp4"
            meta, technical = media.export_video(
                work / "generated.mp4",
                stored_path(audio.path),
                path,
                duration,
                cfg.output_preset,
                cfg.ai_label,
            )
            stage("VALIDATING_OUTPUT")
            thumb = output_dir / "thumbnail.jpg"
            media.thumbnail(path, thumb)
            technical.update(
                device=telemetry().get("name"),
                source_face_precheck=video.metadata_json.get("face_detection"),
                reference_looped=looped,
                duration_padding="16-frame groups padded then trimmed to full speech",
            )
            check_cancel()
            db.add(
                RenderOutput(
                    job_id=job_id,
                    path=str(path.relative_to(settings.storage_root.resolve())),
                    thumbnail=str(thumb.relative_to(settings.storage_root.resolve())),
                    metadata_json=meta,
                    technical=technical,
                )
            )
            if job.benchmark_id:
                db.add(
                    BenchmarkResult(
                        run_id=job.benchmark_id,
                        job_id=job.id,
                        engine="LatentSync 1.6",
                        metrics={
                            **cost_metrics(job.inference_seconds, duration, cfg.hourly_price),
                            "peak_vram_mb": job.peak_vram_mb,
                            "inference_seconds": job.inference_seconds,
                            "syncnet": technical["syncnet"],
                        },
                    )
                )
            db.flush()
            transition(db, job_id, "COMPLETED")
            completed = True
        except RenderCancelled as exc:
            db.rollback()
            db.refresh(job)
            if job.state not in TERMINAL:
                transition(db, job_id, "INTERRUPTED" if lost_lease.is_set() else "CANCELLED", error=str(exc))
        except Exception as exc:
            db.rollback()
            db.refresh(job)
            # Only controlled adapter/media messages can reach the UI.
            message = (
                str(exc)
                if isinstance(exc, (media.MediaError, RuntimeError))
                else "Render failed; inspect local diagnostics"
            )
            logger.exception("Render %s failed", job_id)
            if job.state not in TERMINAL:
                transition(
                    db, job_id, "CANCELLED" if job.cancel_requested else "FAILED", error=message[:1000]
                )
        finally:
            heartbeat_done.set()
            diagnostic = settings.storage_root / "diagnostics" / job_id
            if (work / "inference.log").exists():
                diagnostic.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(work / "inference.log", diagnostic / "inference.log")
            shutil.rmtree(work, ignore_errors=True)
            if not completed:
                shutil.rmtree(output_dir, ignore_errors=True)
