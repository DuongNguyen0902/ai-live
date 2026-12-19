import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, inspect

from backend.app.services.tts import normalize
from engines.latentsync.adapter import LatentSync15Engine
from engines.latentsync.config import checkpoint_health, manifest
from scripts.bootstrap_models import replace_once


def test_model_manifest_is_immutable_15():
    m = manifest()
    assert m["version"] == "1.5" and m["face_resolution"] == 256
    assert len(m["source_revision"]) == 40 and len(m["model_revision"]) == 40
    assert m["model_repository"] == "ByteDance/LatentSync-1.5"
    assert any(a["path"] == "vae/diffusion_pytorch_model.safetensors" for a in m["assets"])
    assert all(len(a["sha256"]) == 64 and len(a["revision"]) == 40 for a in m["assets"])
    cfg = SimpleNamespace(steps=30, guidance=2.0, seed=1247)
    command = LatentSync15Engine.command(Path("/tmp/v.mp4"), Path("/tmp/a.wav"), Path("/tmp/o.mp4"), cfg)
    assert "--temp_dir" not in command and "configs/unet/stage2.yaml" in command
    assert "stage2_512.yaml" not in " ".join(command)


def test_missing_models_block_inference(tmp_path):
    health = checkpoint_health(tmp_path)
    assert not health["ready"] and health["errors"]


def test_patch_fails_closed_on_source_change():
    with pytest.raises(RuntimeError):
        replace_once("a a", "a", "b")
    assert replace_once("a c", "a", "b") == "b c"


def test_vietnamese_numbers_currency_dates_and_abbreviations():
    normalized = normalize("Giá 299.000 VND, ngày 20/12/2026 tại TP.HCM. 5 kg.")
    assert "hai trăm chín mươi chín nghìn đồng" in normalized
    assert "ngày ngày" not in normalized
    assert "Thành phố Hồ Chí Minh" in normalized
    assert "năm ki lô gam" in normalized
    assert not any(c.isdigit() for c in normalized)


def test_real_alembic_upgrade_downgrade_and_reupgrade(tmp_path):
    db = tmp_path / "migration.db"
    root = Path(__file__).resolve().parents[2]
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{db}"}
    for direction, revision in [("upgrade", "head"), ("downgrade", "base"), ("upgrade", "head")]:
        subprocess.run(
            [sys.executable, "-m", "alembic", "-c", "backend/alembic.ini", direction, revision],
            cwd=root,
            env=env,
            check=True,
            capture_output=True,
        )
    engine = create_engine(f"sqlite:///{db}")
    names = set(inspect(engine).get_table_names())
    assert {
        "media_assets",
        "scripts",
        "audio_assets",
        "render_jobs",
        "render_outputs",
        "render_configs",
        "gpu_snapshots",
        "benchmark_runs",
        "benchmark_results",
        "quality_reviews",
        "model_registry",
        "app_settings",
    }.issubset(names)
    assert inspect(engine).get_foreign_keys("render_jobs")
    engine.dispose()
