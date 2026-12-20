import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, inspect

from backend.app.services.tts import normalize
from engines.latentsync.adapter import LatentSync16Engine
from engines.latentsync.config import checkpoint_health, manifest
from scripts.bootstrap_models import replace_once


def test_model_manifest_is_immutable_16():
    m = manifest()
    assert m["version"] == "1.6" and m["face_resolution"] == 512
    assert len(m["source_revision"]) == 40 and len(m["model_revision"]) == 40
    assert m["model_repository"] == "ByteDance/LatentSync-1.6"
    assert any(a["path"] == "vae/diffusion_pytorch_model.safetensors" for a in m["assets"])
    assert all(len(a["sha256"]) == 64 and len(a["revision"]) == 40 for a in m["assets"])
    cfg = SimpleNamespace(steps=30, guidance=2.0, seed=1247)
    command = LatentSync16Engine.command(Path("/tmp/v.mp4"), Path("/tmp/a.wav"), Path("/tmp/o.mp4"), cfg)
    assert "--temp_dir" not in command and "configs/unet/stage2.yaml" in command
    assert "stage2_512.yaml" not in " ".join(command)


def test_missing_models_block_inference(tmp_path):
    health = checkpoint_health(tmp_path)
    assert not health["ready"] and health["errors"]


def test_patch_fails_closed_on_source_change():
    with pytest.raises(RuntimeError):
        replace_once("a a", "a", "b")
    assert replace_once("a c", "a", "b") == "b c"


@pytest.mark.parametrize("modified", [False, True])
@pytest.mark.parametrize("installed_resolution", [256, 512])
def test_upgrade_existing_source_to_512_requires_valid_receipt(
    tmp_path, monkeypatch, modified, installed_resolution
):
    from scripts import bootstrap_models as bootstrap

    config = tmp_path / "stage2.yaml"
    original_config = "data:\n  resolution: 256\nmodel:\n  cross_attention_dim: 384\n"
    config.write_text(original_config.replace("256", str(installed_resolution)))
    runtime = tmp_path / "inference.py"
    runtime.write_text("# pinned runtime\n")
    image = tmp_path / "latentsync/utils/image_processor.py"
    image.parent.mkdir(parents=True)
    image.write_text("import face_alignment\ndetected_faces = self.fa.get_landmarks(image)\n")
    files = {str(p.relative_to(tmp_path)): bootstrap.sha256(p) for p in [config, runtime, image]}
    pinned = {
        "source_revision": "a" * 40,
        "source_files": {**files, config.name: hashlib.sha256(original_config.encode()).hexdigest()},
        "config": config.name,
        "config_sha256": hashlib.sha256(original_config.encode()).hexdigest(),
        "face_resolution": 512,
    }
    (tmp_path / ".source.json").write_text(json.dumps({"revision": "a" * 40, "files": files}))
    monkeypatch.setattr(bootstrap, "manifest", lambda: pinned)
    if modified:
        runtime.write_text("# changed runtime\n")
        with pytest.raises(RuntimeError, match="modified after install"):
            bootstrap.source(tmp_path)
        assert f"resolution: {installed_resolution}" in config.read_text()
    else:
        bootstrap.source(tmp_path)
        bootstrap.source(tmp_path)  # Restart remains idempotent.
        bootstrap.verify_source(tmp_path)
        assert "resolution: 512" in config.read_text()
        assert "single_face_landmarks(self.fa, image)" in image.read_text()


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
