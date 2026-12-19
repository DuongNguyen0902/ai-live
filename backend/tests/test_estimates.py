from backend.app.models import RenderConfig, RenderJob, RenderOutput
from backend.app.services.estimates import estimate


def test_cost_estimate_needs_three_matching_measured_renders(uploaded):
    video, audio, client, sessions, _ = uploaded
    from backend.app.models import MediaAsset

    with sessions() as db:
        v, a = db.get(MediaAsset, video["id"]), db.get(MediaAsset, audio["id"])
        for seconds in [9, 12, 15]:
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
            db.add(cfg)
            db.flush()
            job = RenderJob(
                name="test measured history",
                video_id=v.id,
                audio_id=a.id,
                config_id=cfg.id,
                state="COMPLETED",
                inference_seconds=seconds,
            )
            db.add(job)
            db.flush()
            db.add(
                RenderOutput(
                    job_id=job.id,
                    path="test/unused.mp4",
                    metadata_json={"duration": 1.1},
                    technical={"device": "TEST-ONLY-GPU", "model_version": "1.6"},
                )
            )
            db.commit()
            result = estimate(db, v, a, 30, 1.5, "Original", 0.5, "TEST-ONLY-GPU")
            if seconds < 15:
                assert not result["available"] and result["estimated_gpu_usd"] is None
        assert result["available"] and result["estimated_seconds"] == 12
        assert not estimate(db, v, a, 30, 2.0, "Original", 0.5, "TEST-ONLY-GPU")["available"]
        assert not estimate(db, v, a, 30, 1.5, "Original", 0.5, "different GPU")["available"]
