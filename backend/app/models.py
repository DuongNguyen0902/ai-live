from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def utcnow():
    return datetime.now(timezone.utc)


class Row:
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=lambda: str(uuid4()))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class MediaAsset(Row, Base):
    __tablename__ = "media_assets"
    kind: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(180))
    path: Mapped[str] = mapped_column(String(300), unique=True)
    thumbnail: Mapped[str | None] = mapped_column(String(300))
    size_bytes: Mapped[int] = mapped_column(Integer)
    metadata_json: Mapped[dict] = mapped_column(JSON)
    rights_confirmed: Mapped[bool] = mapped_column(Boolean)


class Script(Row, Base):
    __tablename__ = "scripts"
    text: Mapped[str] = mapped_column(Text)
    normalized: Mapped[str] = mapped_column(Text)
    voice: Mapped[str] = mapped_column(String(80))
    provider: Mapped[str] = mapped_column(String(20))


class AudioAsset(Row, Base):
    __tablename__ = "audio_assets"
    media_id: Mapped[str] = mapped_column(ForeignKey("media_assets.id"), unique=True)
    script_id: Mapped[str | None] = mapped_column(ForeignKey("scripts.id"))


class RenderConfig(Row, Base):
    __tablename__ = "render_configs"
    preset: Mapped[str] = mapped_column(String(30))
    steps: Mapped[int] = mapped_column(Integer)
    guidance: Mapped[float] = mapped_column(Float)
    seed: Mapped[int] = mapped_column(Integer)
    hourly_price: Mapped[float] = mapped_column(Float)
    output_preset: Mapped[str] = mapped_column(String(30))
    duration_strategy: Mapped[str] = mapped_column(String(12))
    ai_label: Mapped[bool] = mapped_column(Boolean, default=False)


class BenchmarkRun(Row, Base):
    __tablename__ = "benchmark_runs"
    name: Mapped[str] = mapped_column(String(160))
    video_id: Mapped[str] = mapped_column(ForeignKey("media_assets.id"))
    audio_id: Mapped[str] = mapped_column(ForeignKey("media_assets.id"))
    musetalk_id: Mapped[str | None] = mapped_column(ForeignKey("media_assets.id"))
    baseline_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)


class RenderJob(Row, Base):
    __tablename__ = "render_jobs"
    name: Mapped[str] = mapped_column(String(160))
    video_id: Mapped[str] = mapped_column(ForeignKey("media_assets.id"), index=True)
    audio_id: Mapped[str] = mapped_column(ForeignKey("media_assets.id"))
    config_id: Mapped[str] = mapped_column(ForeignKey("render_configs.id"))
    benchmark_id: Mapped[str | None] = mapped_column(ForeignKey("benchmark_runs.id"), index=True)
    state: Mapped[str] = mapped_column(String(24), default="QUEUED", index=True)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)
    logs: Mapped[str] = mapped_column(Text, default="")
    inference_seconds: Mapped[float | None] = mapped_column(Float)
    peak_vram_mb: Mapped[float | None] = mapped_column(Float)


class RenderOutput(Row, Base):
    __tablename__ = "render_outputs"
    job_id: Mapped[str] = mapped_column(ForeignKey("render_jobs.id"), unique=True)
    path: Mapped[str] = mapped_column(String(300))
    thumbnail: Mapped[str | None] = mapped_column(String(300))
    metadata_json: Mapped[dict] = mapped_column(JSON)
    technical: Mapped[dict] = mapped_column(JSON)


class GpuSnapshot(Row, Base):
    __tablename__ = "gpu_snapshots"
    job_id: Mapped[str | None] = mapped_column(ForeignKey("render_jobs.id"), index=True)
    telemetry: Mapped[dict] = mapped_column(JSON)


class BenchmarkResult(Row, Base):
    __tablename__ = "benchmark_results"
    run_id: Mapped[str] = mapped_column(ForeignKey("benchmark_runs.id"), index=True)
    job_id: Mapped[str | None] = mapped_column(ForeignKey("render_jobs.id"), unique=True)
    engine: Mapped[str] = mapped_column(String(40))
    metrics: Mapped[dict] = mapped_column(JSON)


class QualityReview(Row, Base):
    __tablename__ = "quality_reviews"
    job_id: Mapped[str | None] = mapped_column(ForeignKey("render_jobs.id"), index=True)
    benchmark_result_id: Mapped[str | None] = mapped_column(ForeignKey("benchmark_results.id"), index=True)
    scores: Mapped[dict] = mapped_column(JSON)
    notes: Mapped[str] = mapped_column(Text, default="")


class ModelRegistry(Row, Base):
    __tablename__ = "model_registry"
    name: Mapped[str] = mapped_column(String(30), unique=True)
    version: Mapped[str] = mapped_column(String(10))
    manifest: Mapped[dict] = mapped_column(JSON)


class AppSetting(Base):
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)


Index("ix_jobs_queue", RenderJob.state, RenderJob.created_at)
