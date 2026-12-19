from datetime import datetime, timezone

from sqlalchemy import select, update

from ..models import RenderJob, utcnow

TERMINAL = {"COMPLETED", "FAILED", "CANCELLED", "INTERRUPTED"}
STAGES = [
    "QUEUED",
    "VALIDATING",
    "PREPROCESSING",
    "GENERATING_AUDIO",
    "LOADING_MODEL",
    "RENDERING",
    "POSTPROCESSING",
    "VALIDATING_OUTPUT",
    "COMPLETED",
]


def transition(db, job_id, state, **values):
    job = db.get(RenderJob, job_id)
    db.refresh(job)
    old = job.state
    if old in TERMINAL:
        raise ValueError(f"Cannot transition terminal job {old}")
    if state not in TERMINAL and (state not in STAGES or STAGES.index(state) <= STAGES.index(old)):
        raise ValueError(f"Invalid state transition {old} -> {state}")
    if state == "COMPLETED" and old != "VALIDATING_OUTPUT":
        raise ValueError("Output must be validated before completion")
    if state in TERMINAL:
        values["finished_at"] = utcnow()
    values.update(state=state, heartbeat_at=utcnow())
    # Compare-and-swap prevents a cancelling API or watchdog from being overwritten.
    updated = db.execute(
        update(RenderJob)
        .where(
            RenderJob.id == job_id,
            RenderJob.state == old,
            RenderJob.cancel_requested.is_(False) if state == "COMPLETED" else True,
        )
        .values(**values)
    )
    if updated.rowcount != 1:
        db.rollback()
        raise ValueError("Concurrent job state update")
    db.commit()


def append_log(db, job_id, message):
    job = db.get(RenderJob, job_id)
    db.refresh(job)
    job.logs = (job.logs + f"[{utcnow().isoformat()}] {message}\n")[-64000:]
    job.heartbeat_at = utcnow()
    db.commit()


def elapsed(start, end=None):
    if not start:
        return None
    return max(
        0,
        (
            (end or datetime.now(timezone.utc)).replace(tzinfo=timezone.utc)
            - start.replace(tzinfo=timezone.utc)
        ).total_seconds(),
    )


def cost_metrics(seconds, duration, hourly):
    cost = seconds / 3600 * hourly if seconds is not None else None
    minute = cost / (duration / 60) if cost is not None and duration and duration > 0 else None
    return {
        "estimated_gpu_usd": cost,
        "usd_per_video_minute": minute,
        "projected_usd_per_video_hour": minute * 60 if minute is not None else None,
        "real_time_factor": seconds / duration if seconds is not None and duration else None,
        "basis": "Inference subprocess wall time including model load; excludes rented-server idle time",
    }


def recover_stale(db, max_age=60):
    for job in db.scalars(select(RenderJob).where(~RenderJob.state.in_(TERMINAL | {"QUEUED"}))):
        if elapsed(job.heartbeat_at or job.started_at) > max_age:
            transition(db, job.id, "INTERRUPTED", error="Worker heartbeat lost; create a new render to retry")
