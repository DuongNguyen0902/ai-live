import asyncio
import csv
import io
import json
import logging
import re
import shutil
import time
from datetime import datetime
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from redis import Redis
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from engines.latentsync.config import checkpoint_health

from .config import settings, stored_path
from .db import get_db
from .models import (
    AppSetting,
    AudioAsset,
    BenchmarkResult,
    BenchmarkRun,
    GpuSnapshot,
    MediaAsset,
    QualityReview,
    RenderConfig,
    RenderJob,
    RenderOutput,
    Script,
)
from .schemas import (
    BENCHMARK_SCRIPT,
    DEMO_SCRIPT,
    PRESETS,
    AssetResponse,
    BenchmarkRequest,
    JobResponse,
    QualityRequest,
    RenderRequest,
    SettingsPatch,
    TTSRequest,
)
from .services import media, tts
from .services.estimates import estimate
from .services.gpu import telemetry
from .services.jobs import TERMINAL, cost_metrics, elapsed, recover_stale, transition

router = APIRouter(prefix="/api/v1")
logger = logging.getLogger("studio.api")


def fail(code, message, status=400):
    raise HTTPException(status, detail={"code": code, "message": message})


def require(db, model, id):
    obj = db.get(model, str(id))
    if not obj:
        fail("NOT_FOUND", "Không tìm thấy dữ liệu", 404)
    return obj


def read_settings(db):
    row = db.get(AppSetting, "operator")
    return {
        "gpu_hourly_price": settings.gpu_hourly_price,
        "tts_provider": settings.tts_provider,
        **(row.value if row else {}),
    }


def worker_status(db):
    row = db.get(AppSetting, "worker_health")
    data = row.value if row else {}
    online = bool(data and time.time() - data.get("timestamp", 0) < settings.worker_stale_seconds)
    return {**data, "online": online}


def system_gpu(db):
    worker = worker_status(db)
    gpu = worker.get("gpu") if worker["online"] else telemetry()
    return {
        **gpu,
        "worker_online": worker["online"],
        "model_ready": worker.get("model_ready", False),
        "model_error": worker.get("model_error"),
        "cpu_only": settings.cpu_only,
        "render_ready": bool(
            not settings.cpu_only
            and worker["online"]
            and gpu.get("cuda_available")
            and worker.get("model_ready")
        ),
    }


def asset_json(asset):
    return {
        "id": asset.id,
        "name": asset.name,
        "kind": asset.kind,
        "size_bytes": asset.size_bytes,
        "metadata": asset.metadata_json,
        "created_at": asset.created_at.isoformat(),
        "rights_confirmed": asset.rights_confirmed,
        "url": f"/api/v1/assets/{asset.id}/content",
        "thumbnail_url": f"/api/v1/assets/{asset.id}/thumbnail" if asset.thumbnail else None,
    }


def config_json(c):
    return {
        k: getattr(c, k)
        for k in (
            "preset",
            "steps",
            "guidance",
            "seed",
            "hourly_price",
            "output_preset",
            "duration_strategy",
            "ai_label",
        )
    }


def job_json(db, job):
    cfg = db.get(RenderConfig, job.config_id)
    output = db.scalar(select(RenderOutput).where(RenderOutput.job_id == job.id))
    audio = db.get(MediaAsset, job.audio_id)
    duration = output.metadata_json["duration"] if output else audio.metadata_json["duration"]
    queued = (
        db.scalar(
            select(func.count())
            .select_from(RenderJob)
            .where(RenderJob.state == "QUEUED", RenderJob.created_at <= job.created_at)
        )
        if job.state == "QUEUED"
        else None
    )
    eta = None
    if job.state == "RENDERING":
        stage_start = re.search(r"\[([^\]]+)\] RENDERING\n", job.logs)
        if stage_start:
            prediction = estimate(
                db,
                db.get(MediaAsset, job.video_id),
                audio,
                cfg.steps,
                cfg.guidance,
                cfg.output_preset,
                cfg.hourly_price,
                worker_status(db).get("gpu", {}).get("name"),
            )
            if prediction["available"]:
                eta = max(
                    0, prediction["estimated_seconds"] - elapsed(datetime.fromisoformat(stage_start[1]))
                )
    return {
        "id": job.id,
        "name": job.name,
        "state": job.state,
        "created_at": job.created_at.isoformat(),
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        "error": job.error,
        "video_id": job.video_id,
        "audio_id": job.audio_id,
        "config": config_json(cfg),
        "benchmark_id": job.benchmark_id,
        "inference_seconds": job.inference_seconds,
        "peak_vram_mb": job.peak_vram_mb,
        "total_seconds": elapsed(job.started_at, job.finished_at),
        "queue_position": queued,
        "progress": None,
        "eta_seconds": eta,
        "cost": cost_metrics(job.inference_seconds, duration, cfg.hourly_price),
        "output": {
            "metadata": output.metadata_json,
            "technical": output.technical,
            "url": f"/api/v1/renders/{job.id}/content",
            "download_url": f"/api/v1/renders/{job.id}/download",
            "thumbnail_url": f"/api/v1/renders/{job.id}/thumbnail" if output.thumbnail else None,
        }
        if output
        else None,
    }


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": True, "model_version": "1.6"}


@router.get("/readiness")
def readiness(db: Session = Depends(get_db)) -> dict:
    db.execute(text("SELECT 1"))
    try:
        redis_ready = Redis.from_url(settings.redis_url, socket_connect_timeout=1, socket_timeout=1).ping()
    except Exception:
        redis_ready = False
    gpu = system_gpu(db)
    return {
        "application_ready": True,
        "database": True,
        "redis": redis_ready,
        "worker": gpu["worker_online"],
        "render_ready": bool(redis_ready and gpu["render_ready"]),
        "cpu_only": settings.cpu_only,
        "gpu": gpu,
        "model": checkpoint_health(settings.checkpoint_root),
    }


@router.get("/system/gpu")
def gpu(db: Session = Depends(get_db)) -> dict:
    data = system_gpu(db)
    active = db.scalar(select(RenderJob).where(~RenderJob.state.in_(TERMINAL | {"QUEUED"})))
    samples = list(db.scalars(select(GpuSnapshot).order_by(GpuSnapshot.created_at.desc()).limit(120)))
    return {
        **data,
        "active_job": active.id if active else None,
        "history": [{"created_at": s.created_at.isoformat(), **s.telemetry} for s in reversed(samples)],
    }


@router.get("/system/model")
def model() -> dict:
    return checkpoint_health(settings.checkpoint_root)


async def ingest(file, kind, rights, db):
    if not rights:
        fail("RIGHTS_REQUIRED", "Cần xác nhận quyền sử dụng khuôn mặt và giọng nói")
    allowed = {".mp4", ".mov", ".webm"} if kind == "video" else {".wav", ".mp3", ".m4a"}
    extension = Path(file.filename or "").suffix.lower()
    if extension not in allowed:
        fail("UNSUPPORTED_FILE", "Định dạng không được hỗ trợ", 415)
    await run_in_threadpool(media.ensure_disk)
    id = str(uuid4())
    folder = settings.storage_root / "uploads" / id
    folder.mkdir(parents=True)
    raw = folder / ("source" + extension)
    size = 0
    try:
        with raw.open("wb") as target:
            while chunk := await file.read(1024**2):
                size += len(chunk)
                if size > settings.max_upload_mb * 1024**2:
                    fail("UPLOAD_TOO_LARGE", f"File tối đa {settings.max_upload_mb} MB", 413)
                target.write(chunk)
        source_meta = await run_in_threadpool(media.validate_upload, raw, kind)
        thumb = None
        if kind == "audio":
            target = folder / "audio.wav"
            meta = await run_in_threadpool(media.normalize_audio, raw, target)
        else:
            target = folder / "reference.mp4"
            await run_in_threadpool(
                media.ffmpeg,
                "-i",
                raw,
                "-map",
                "0:v:0",
                "-vf",
                "fps=25,scale=trunc(iw/2)*2:trunc(ih/2)*2",
                "-map",
                "0:a:0?",
                "-c:a",
                "aac",
                "-c:v",
                "libx264",
                "-crf",
                "18",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                target,
            )
            meta = await run_in_threadpool(media.probe, target)
            meta["face_detection"] = await run_in_threadpool(media.face_sample, target)
            thumb = folder / "thumbnail.jpg"
            await run_in_threadpool(media.thumbnail, target, thumb)
        meta["original"] = source_meta
        raw.unlink()
        asset = MediaAsset(
            id=id,
            kind=kind,
            name=re.sub(r"[\x00-\x1f]", "", Path(file.filename).name)[:180],
            path=str(target.relative_to(settings.storage_root)),
            thumbnail=str(thumb.relative_to(settings.storage_root)) if thumb else None,
            size_bytes=target.stat().st_size,
            metadata_json=meta,
            rights_confirmed=True,
        )
        db.add(asset)
        db.flush()
        if kind == "audio":
            db.add(AudioAsset(media_id=id))
        db.commit()
        return asset_json(asset)
    except Exception:
        db.rollback()
        shutil.rmtree(folder, ignore_errors=True)
        raise
    finally:
        await file.close()


@router.post("/assets/video", response_model=AssetResponse, status_code=201)
async def upload_video(
    file: UploadFile = File(...), rights_confirmed: bool = Form(...), db: Session = Depends(get_db)
):
    return await ingest(file, "video", rights_confirmed, db)


@router.post("/assets/audio", response_model=AssetResponse, status_code=201)
async def upload_audio(
    file: UploadFile = File(...), rights_confirmed: bool = Form(...), db: Session = Depends(get_db)
):
    return await ingest(file, "audio", rights_confirmed, db)


@router.get("/assets", response_model=list[AssetResponse])
def assets(kind: str | None = None, db: Session = Depends(get_db)):
    query = select(MediaAsset).order_by(MediaAsset.created_at.desc()).limit(100)
    if kind:
        query = query.where(MediaAsset.kind == kind)
    return [asset_json(a) for a in db.scalars(query)]


@router.get("/assets/{id}", response_model=AssetResponse)
def get_asset(id: UUID, db: Session = Depends(get_db)):
    return asset_json(require(db, MediaAsset, id))


@router.get("/assets/{id}/content")
def asset_content(id: UUID, download: bool = False, db: Session = Depends(get_db)):
    asset = require(db, MediaAsset, id)
    path = stored_path(asset.path)
    return FileResponse(
        path,
        media_type="video/mp4" if asset.kind == "video" else "audio/wav",
        filename=path.name if download else None,
    )


@router.get("/assets/{id}/thumbnail")
def asset_thumb(id: UUID, db: Session = Depends(get_db)):
    asset = require(db, MediaAsset, id)
    if not asset.thumbnail:
        fail("NOT_FOUND", "Thumbnail unavailable", 404)
    return FileResponse(stored_path(asset.thumbnail), media_type="image/jpeg")


@router.delete("/assets/{id}", status_code=204)
def delete_asset(id: UUID, db: Session = Depends(get_db)):
    asset = require(db, MediaAsset, id)
    # Keep media referenced by any historical render or benchmark for reproducibility.
    paths = [stored_path(asset.path)] + ([stored_path(asset.thumbnail)] if asset.thumbnail else [])
    try:
        for row in db.scalars(select(AudioAsset).where(AudioAsset.media_id == str(id))):
            db.delete(row)
        db.delete(asset)
        db.commit()
    except IntegrityError:
        db.rollback()
        fail("ASSET_IN_USE", "Media đang được dùng bởi render hoặc benchmark", 409)
    for p in paths:
        p.unlink(missing_ok=True)


@router.get("/tts/voices")
def voices(db: Session = Depends(get_db)) -> dict:
    return {
        "provider": read_settings(db)["tts_provider"],
        "network_required": True,
        "voices": [
            {"id": "vi-VN-HoaiMyNeural", "name": "Hoài My · Nữ"},
            {"id": "vi-VN-NamMinhNeural", "name": "Nam Minh · Nam"},
        ],
    }


@router.post("/tts/generate", response_model=AssetResponse, status_code=201)
async def generate_tts(body: TTSRequest, db: Session = Depends(get_db)):
    media.ensure_disk()
    provider_name = read_settings(db)["tts_provider"]
    id = str(uuid4())
    folder = settings.storage_root / "audio" / id
    folder.mkdir(parents=True)
    raw, output = folder / "tts.mp3", folder / "speech.wav"
    try:
        normalized = tts.normalize(body.text)
        await asyncio.wait_for(
            tts.provider(provider_name).synthesize(normalized, body.voice, body.speed, raw), 120
        )
        await run_in_threadpool(media.validate_upload, raw, "audio")
        meta = await run_in_threadpool(media.normalize_audio, raw, output)
        raw.unlink()
        script = Script(text=body.text, normalized=normalized, voice=body.voice, provider=provider_name)
        db.add(script)
        db.flush()
        meta.update(provider=provider_name, normalized_text=normalized)
        asset = MediaAsset(
            id=id,
            kind="audio",
            name="Giọng đọc tiếng Việt.wav",
            path=str(output.relative_to(settings.storage_root)),
            size_bytes=output.stat().st_size,
            metadata_json=meta,
            rights_confirmed=True,
        )
        db.add(asset)
        db.flush()
        db.add(AudioAsset(media_id=id, script_id=script.id))
        db.commit()
        return asset_json(asset)
    except Exception as exc:
        db.rollback()
        shutil.rmtree(folder, ignore_errors=True)
        logger.warning("TTS failed (%s)", type(exc).__name__)
        if isinstance(exc, (ValueError, media.MediaError)):
            fail("TTS_UNAVAILABLE", str(exc), 422)
        fail(
            "TTS_UNAVAILABLE",
            "Dịch vụ giọng đọc chưa phản hồi sau các lần thử. Hãy thử lại sau hoặc tải audio có sẵn.",
            502,
        )


def check_render(db, body):
    video, audio = require(db, MediaAsset, body.video_id), require(db, MediaAsset, body.audio_id)
    if video.kind != "video" or audio.kind != "audio":
        fail("INVALID_INPUT", "Cần một video và một audio hợp lệ")
    if not video.rights_confirmed or not audio.rights_confirmed:
        fail("RIGHTS_REQUIRED", "Cần xác nhận quyền sử dụng media")
    if audio.metadata_json["duration"] > settings.max_clip_seconds:
        fail("AUDIO_TOO_LONG", "Audio vượt giới hạn thời lượng POC")
    if (
        audio.metadata_json["duration"] > video.metadata_json["duration"] + 0.04
        and body.duration_strategy == "reject"
    ):
        fail("DURATION_MISMATCH", "Audio dài hơn video. Chọn lặp hoặc tải video dài hơn", 422)
    if video.metadata_json.get("face_detection", {}).get("max_faces", 0) > 1:
        fail("MULTIPLE_FACES", "Chọn video chỉ có một khuôn mặt", 422)
    media.ensure_disk()
    if not system_gpu(db)["render_ready"]:
        fail("GPU_NOT_READY", "GPU NOT CONNECTED hoặc worker/model chưa sẵn sàng. Chạy doctor.sh", 503)


def add_job(db, body, benchmark_id=None):
    cfg = RenderConfig(
        preset=body.preset,
        steps=body.steps,
        guidance=body.guidance,
        seed=body.seed,
        hourly_price=body.hourly_price,
        output_preset=body.output_preset,
        duration_strategy=body.duration_strategy,
        ai_label=body.ai_label,
    )
    db.add(cfg)
    db.flush()
    job = RenderJob(
        name=body.name,
        video_id=str(body.video_id),
        audio_id=str(body.audio_id),
        config_id=cfg.id,
        benchmark_id=benchmark_id,
    )
    db.add(job)
    db.flush()
    return job


def dispatch(db, jobs):
    from worker.worker import render_task

    try:
        for job in jobs:
            render_task.apply_async(args=[job.id], task_id=job.id, queue="gpu")
    except Exception:
        # A partially published benchmark is explicitly failed; duplicate deliveries cannot claim it.
        for job in jobs:
            db.refresh(job)
            if job.state == "QUEUED":
                transition(db, job.id, "FAILED", error="Redis queue unavailable; submit a new job")
        fail("QUEUE_UNAVAILABLE", "Không kết nối được hàng đợi render", 503)


@router.post("/renders", response_model=JobResponse, status_code=202)
def create_render(body: RenderRequest, db: Session = Depends(get_db)):
    check_render(db, body)
    job = add_job(db, body)
    db.commit()
    dispatch(db, [job])
    return job_json(db, job)


@router.get("/renders", response_model=list[JobResponse])
def list_renders(
    status: str | None = None,
    preset: str | None = None,
    after: datetime | None = None,
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
):
    recover_stale(db, settings.worker_stale_seconds + 30)
    query = select(RenderJob).order_by(RenderJob.created_at.desc()).limit(limit)
    if status:
        query = query.where(RenderJob.state == status)
    if after:
        query = query.where(RenderJob.created_at >= after)
    if preset:
        query = query.join(RenderConfig).where(RenderConfig.preset == preset)
    return [job_json(db, j) for j in db.scalars(query)]


@router.get("/renders/{id}", response_model=JobResponse)
def render_detail(id: UUID, db: Session = Depends(get_db)):
    recover_stale(db, settings.worker_stale_seconds + 30)
    return job_json(db, require(db, RenderJob, id))


@router.post("/renders/{id}/cancel", response_model=JobResponse)
def cancel_render(id: UUID, db: Session = Depends(get_db)):
    job = require(db, RenderJob, id)
    if job.state in TERMINAL:
        fail("JOB_FINISHED", "Job đã kết thúc", 409)
    job.cancel_requested = True
    db.commit()
    if job.state == "QUEUED":
        transition(db, job.id, "CANCELLED")
    return job_json(db, job)


@router.get("/renders/{id}/logs")
def render_logs(id: UUID, db: Session = Depends(get_db)) -> dict:
    return {"logs": require(db, RenderJob, id).logs}


@router.get("/renders/{id}/download")
@router.get("/renders/{id}/content")
def render_content(id: UUID, download: bool = False, db: Session = Depends(get_db)):
    job = require(db, RenderJob, id)
    output = db.scalar(select(RenderOutput).where(RenderOutput.job_id == job.id))
    if not output or job.state != "COMPLETED":
        fail("OUTPUT_UNAVAILABLE", "Video chưa hoàn tất", 404)
    return FileResponse(
        stored_path(output.path), media_type="video/mp4", filename=f"ai-video-{id}.mp4" if download else None
    )


@router.get("/renders/{id}/thumbnail")
def render_thumbnail(id: UUID, db: Session = Depends(get_db)):
    output = db.scalar(select(RenderOutput).where(RenderOutput.job_id == str(id)))
    if not output or not output.thumbnail:
        fail("NOT_FOUND", "Thumbnail unavailable", 404)
    return FileResponse(stored_path(output.thumbnail), media_type="image/jpeg")


@router.delete("/renders/{id}", status_code=204)
def delete_render(id: UUID, db: Session = Depends(get_db)):
    job = require(db, RenderJob, id)
    if job.state not in TERMINAL:
        fail("JOB_ACTIVE", "Hủy job trước khi xóa", 409)
    if job.benchmark_id:
        fail("BENCHMARK_IN_USE", "Giữ kết quả trong benchmark để đối chiếu", 409)
    output = db.scalar(select(RenderOutput).where(RenderOutput.job_id == job.id))
    paths = [stored_path(output.path), stored_path(output.thumbnail)] if output and output.thumbnail else []
    for review in db.scalars(select(QualityReview).where(QualityReview.job_id == job.id)):
        db.delete(review)
    for snapshot in db.scalars(select(GpuSnapshot).where(GpuSnapshot.job_id == job.id)):
        db.delete(snapshot)
    if output:
        db.delete(output)
    config = db.get(RenderConfig, job.config_id)
    db.delete(job)
    db.flush()
    db.delete(config)
    db.commit()
    for p in paths:
        p.unlink(missing_ok=True)


@router.post("/benchmarks", status_code=202)
def create_benchmark(body: BenchmarkRequest, db: Session = Depends(get_db)) -> dict:
    check_render(db, body)
    if body.musetalk_id:
        baseline = require(db, MediaAsset, body.musetalk_id)
        if baseline.kind != "video" or not baseline.metadata_json.get("original", {}).get("has_audio"):
            fail("INVALID_BASELINE", "MuseTalk phải là video có audio gốc", 422)
        audio = require(db, MediaAsset, body.audio_id)
        if abs(baseline.metadata_json["duration"] - audio.metadata_json["duration"]) > 0.2:
            fail("INVALID_BASELINE", "Thời lượng MuseTalk không khớp audio", 422)
    run = BenchmarkRun(
        name=body.name,
        video_id=str(body.video_id),
        audio_id=str(body.audio_id),
        musetalk_id=str(body.musetalk_id) if body.musetalk_id else None,
        baseline_confirmed=body.baseline_confirmed,
    )
    db.add(run)
    db.flush()
    jobs = []
    for preset in body.presets:
        request = RenderRequest(
            **{
                **body.model_dump(),
                "preset": preset,
                "steps": PRESETS[preset][0],
                "guidance": PRESETS[preset][1],
            }
        )
        jobs.append(add_job(db, request, run.id))
    if body.musetalk_id:
        db.add(
            BenchmarkResult(
                run_id=run.id,
                engine="MuseTalk 1.5 (operator supplied)",
                metrics={
                    "inference_seconds": None,
                    "peak_vram_mb": None,
                    "estimated_gpu_usd": None,
                    "syncnet": None,
                    "source_match": "operator attestation; not independently proven",
                },
            )
        )
    db.commit()
    dispatch(db, jobs)
    return benchmark_json(db, run)


def benchmark_json(db, run):
    jobs = list(
        db.scalars(select(RenderJob).where(RenderJob.benchmark_id == run.id).order_by(RenderJob.created_at))
    )
    results = list(db.scalars(select(BenchmarkResult).where(BenchmarkResult.run_id == run.id)))
    return {
        "id": run.id,
        "name": run.name,
        "created_at": run.created_at.isoformat(),
        "video_id": run.video_id,
        "audio_id": run.audio_id,
        "musetalk_id": run.musetalk_id,
        "state": "RUNNING"
        if any(j.state not in TERMINAL for j in jobs)
        else "COMPLETED"
        if all(j.state == "COMPLETED" for j in jobs)
        else "FINISHED_WITH_ERRORS",
        "jobs": [job_json(db, j) for j in jobs],
        "baseline": [
            {
                "id": r.id,
                "engine": r.engine,
                "metrics": r.metrics,
                "reviews": [
                    {"scores": q.scores, "notes": q.notes}
                    for q in db.scalars(
                        select(QualityReview).where(QualityReview.benchmark_result_id == r.id)
                    )
                ],
            }
            for r in results
            if not r.job_id
        ],
    }


@router.get("/benchmarks")
def benchmarks(db: Session = Depends(get_db)) -> list[dict]:
    return [
        benchmark_json(db, b)
        for b in db.scalars(select(BenchmarkRun).order_by(BenchmarkRun.created_at.desc()).limit(50))
    ]


@router.get("/benchmarks/{id}")
@router.get("/benchmarks/{id}/results")
def benchmark_detail(id: UUID, db: Session = Depends(get_db)) -> dict:
    recover_stale(db, settings.worker_stale_seconds + 30)
    return benchmark_json(db, require(db, BenchmarkRun, id))


@router.get("/benchmarks/{id}/export")
def benchmark_export(
    id: UUID, format: str = Query("json", pattern="^(json|csv)$"), db: Session = Depends(get_db)
):
    data = benchmark_json(db, require(db, BenchmarkRun, id))
    data["quality_reviews"] = {j["id"]: quality(j["id"], db) for j in data["jobs"]}
    if format == "json":
        body, mime = json.dumps(data, ensure_ascii=False, indent=2), "application/json"
    else:
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(
            [
                "engine",
                "preset",
                "state",
                "inference_seconds",
                "peak_vram_mb",
                "estimated_gpu_usd",
                "real_time_factor",
                "syncnet",
                "human_scores_json",
            ]
        )
        for j in data["jobs"]:
            writer.writerow(
                [
                    "LatentSync 1.6",
                    j["config"]["preset"],
                    j["state"],
                    j["inference_seconds"],
                    j["peak_vram_mb"],
                    j["cost"]["estimated_gpu_usd"],
                    j["cost"]["real_time_factor"],
                    "N/A",
                    json.dumps(data["quality_reviews"][j["id"]]["reviews"], ensure_ascii=False),
                ]
            )
        for b in data["baseline"]:
            writer.writerow(["MuseTalk 1.5", "", "IMPORTED", "", "", "", "", "N/A", json.dumps(b["reviews"])])
        body, mime = "\ufeff" + buffer.getvalue(), "text/csv"
    return Response(
        body,
        media_type=mime,
        headers={"Content-Disposition": f"attachment; filename=benchmark-{id}.{format}"},
    )


@router.post("/quality/review", status_code=201)
def submit_review(body: QualityRequest, db: Session = Depends(get_db)) -> dict:
    if body.job_id:
        job = require(db, RenderJob, body.job_id)
        if job.state != "COMPLETED":
            fail("OUTPUT_UNAVAILABLE", "Chỉ đánh giá video đã hoàn tất", 409)
    else:
        require(db, BenchmarkResult, body.benchmark_result_id)
    review = QualityReview(
        job_id=str(body.job_id) if body.job_id else None,
        benchmark_result_id=str(body.benchmark_result_id) if body.benchmark_result_id else None,
        scores=body.scores,
        notes=body.notes,
    )
    db.add(review)
    db.commit()
    return {
        "id": review.id,
        "scores": review.scores,
        "composite_score": None,
        "explanation": "Human scores kept separate; cost/speed utility scales have not been calibrated",
    }


@router.get("/quality/{render_id}")
def quality(render_id: UUID, db: Session = Depends(get_db)) -> dict:
    require(db, RenderJob, render_id)
    output = db.scalar(select(RenderOutput).where(RenderOutput.job_id == str(render_id)))
    reviews = db.scalars(select(QualityReview).where(QualityReview.job_id == str(render_id)))
    return {
        "technical": output.technical if output else None,
        "reviews": [
            {"id": q.id, "scores": q.scores, "notes": q.notes, "created_at": q.created_at.isoformat()}
            for q in reviews
        ],
        "weights": {
            "vietnamese_lipsync": 0.35,
            "mouth_and_teeth": 0.20,
            "identity": 0.15,
            "temporal_consistency": 0.10,
            "preservation": 0.10,
            "gpu_cost": 0.05,
            "speed": 0.05,
        },
        "composite_score": None,
    }


@router.get("/settings")
def get_settings(db: Session = Depends(get_db)) -> dict:
    return {
        **read_settings(db),
        "max_clip_seconds": settings.max_clip_seconds,
        "max_upload_mb": settings.max_upload_mb,
        "cpu_only": settings.cpu_only,
        "presets": {k: {"steps": v[0], "guidance": v[1]} for k, v in PRESETS.items()},
        "demo_script": DEMO_SCRIPT,
        "benchmark_script": BENCHMARK_SCRIPT,
        "tts_disclosure": "Edge demo và external TTS gửi văn bản qua mạng. Media chỉ xử lý nội bộ.",
        "external_tts_configured": bool(settings.external_tts_url),
    }


@router.patch("/settings")
def update_settings(body: SettingsPatch, db: Session = Depends(get_db)) -> dict:
    value = {**read_settings(db), **body.model_dump(exclude_none=True)}
    row = db.get(AppSetting, "operator")
    if row:
        row.value = value
    else:
        db.add(AppSetting(key="operator", value=value))
    db.commit()
    return get_settings(db)


@router.get("/estimates")
def render_estimate(
    video_id: UUID,
    audio_id: UUID,
    steps: int = Query(30, ge=1, le=50),
    guidance: float = Query(1.5, ge=1, le=2.5),
    output_preset: str = "Original",
    hourly_price: float = Query(0.5, ge=0, le=1000),
    db: Session = Depends(get_db),
) -> dict:
    video, audio = require(db, MediaAsset, video_id), require(db, MediaAsset, audio_id)
    if video.kind != "video" or audio.kind != "audio":
        fail("INVALID_INPUT", "Cần một video và một audio")
    return estimate(
        db,
        video,
        audio,
        steps,
        guidance,
        output_preset,
        hourly_price,
        worker_status(db).get("gpu", {}).get("name"),
    )
