from statistics import median

from sqlalchemy import select

from ..models import MediaAsset, RenderConfig, RenderJob, RenderOutput


def estimate(db, video, audio, steps, guidance, output_preset, hourly_price, device):
    duration = audio.metadata_json["duration"]
    results = []
    if device:
        query = (
            select(RenderJob, RenderOutput, RenderConfig)
            .join(RenderOutput, RenderOutput.job_id == RenderJob.id)
            .join(RenderConfig, RenderConfig.id == RenderJob.config_id)
            .where(
                RenderJob.state == "COMPLETED",
                RenderConfig.steps == steps,
                RenderConfig.guidance == guidance,
                RenderConfig.output_preset == output_preset,
            )
            .order_by(RenderJob.created_at.desc())
            .limit(50)
        )
        for job, output, config in db.execute(query):
            source = db.get(MediaAsset, job.video_id)
            m = output.metadata_json
            if (
                output.technical.get("device") == device
                and output.technical.get("model_version") == "1.6"
                and source.metadata_json["width"] == video.metadata_json["width"]
                and source.metadata_json["height"] == video.metadata_json["height"]
                and 0.75 * duration <= m["duration"] <= 1.25 * duration
                and job.inference_seconds
            ):
                results.append(job.inference_seconds * duration / m["duration"])
    seconds = median(results) if len(results) >= 3 else None
    return {
        "available": seconds is not None,
        "sample_count": len(results),
        "estimated_seconds": seconds,
        "estimated_gpu_usd": seconds / 3600 * hourly_price if seconds is not None else None,
        "basis": "At least 3 completed jobs on the same GPU, steps, guidance, input dimensions and export preset; durations within 25%. Includes model load.",
        "reason": None if seconds is not None else "Cần ít nhất 3 lần render tương đương trên cùng GPU",
    }
