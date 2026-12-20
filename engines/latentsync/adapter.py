import os
import signal
import subprocess
import sys
import time
from abc import ABC, abstractmethod
from pathlib import Path

from backend.app.config import ROOT, settings
from backend.app.services.gpu import telemetry
from engines.latentsync.config import checkpoint_health, manifest, sha256
from scripts.bootstrap_models import link_face_cache, verify_source


class RenderCancelled(Exception):
    pass


class BaseLipSyncEngine(ABC):
    @abstractmethod
    def prepare(self): ...

    @abstractmethod
    def health_check(self): ...

    @abstractmethod
    def generate(self, request, on_tick, cancelled): ...


class LatentSync16Engine(BaseLipSyncEngine):
    def prepare(self):
        m = manifest()
        if m["version"] != "1.6" or m["model_repository"] != "ByteDance/LatentSync-1.6":
            raise RuntimeError("Wrong model version; only LatentSync 1.6 is allowed")
        verify_source(settings.upstream_root)
        health = checkpoint_health(settings.checkpoint_root)
        if not health["ready"]:
            raise RuntimeError("; ".join(health["errors"]))
        # Rehash at each worker startup (not on every UI poll).
        for asset in m["assets"]:
            if sha256(settings.checkpoint_root / asset["path"]) != asset["sha256"]:
                raise RuntimeError("Checkpoint checksum mismatch: " + asset["path"])
        link_face_cache(settings.checkpoint_root)

    def health_check(self):
        gpu = telemetry(check_torch=True)
        model = checkpoint_health(settings.checkpoint_root)
        return {
            "ready": gpu["available"] and gpu["cuda_available"] and model["ready"],
            "gpu": gpu,
            "model": model,
        }

    @staticmethod
    def command(video, audio, output, config):
        return [
            sys.executable,
            "-u",
            "-m",
            "scripts.inference",
            "--unet_config_path",
            "configs/unet/stage2.yaml",
            "--inference_ckpt_path",
            "checkpoints/latentsync_unet.pt",
            "--inference_steps",
            str(config.steps),
            "--guidance_scale",
            str(config.guidance),
            "--seed",
            str(config.seed),
            "--video_path",
            str(video),
            "--audio_path",
            str(audio),
            "--video_out_path",
            str(output),
        ]

    def generate(self, request, on_tick, cancelled):
        if not self.health_check()["ready"]:
            raise RuntimeError("GPU, CUDA or verified checkpoints unavailable")
        work = Path(request["work"])
        for name in ("configs", "scripts", "latentsync"):
            (work / name).symlink_to((settings.upstream_root / name).resolve(), target_is_directory=True)
        (work / "checkpoints").symlink_to(settings.checkpoint_root.resolve(), target_is_directory=True)
        env = {
            **os.environ,
            "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "STUDIO_VAE_PATH": str((settings.checkpoint_root / "vae").resolve()),
            "TOKENIZERS_PARALLELISM": "false",
            "PYTHONPATH": os.pathsep.join((str(work), str(ROOT))),
        }
        log_path = work / "inference.log"
        start = time.monotonic()
        peak = 0
        with log_path.open("w") as log:
            process = subprocess.Popen(
                self.command(request["video"], request["audio"], request["output"], request["config"]),
                cwd=work,
                env=env,
                stdout=log,
                stderr=log,
                start_new_session=True,
            )
            try:
                while process.poll() is None:
                    if cancelled():
                        raise RenderCancelled("Cancelled by operator")
                    if time.monotonic() - start > settings.render_timeout_seconds:
                        raise RuntimeError("Inference timed out")
                    gpu = telemetry()
                    peak = max(peak, gpu.get("used_mb") or 0)
                    on_tick(gpu)
                    time.sleep(1)
                if process.returncode:
                    text = log_path.read_text(errors="replace")[-6000:]
                    if "out of memory" in text.lower():
                        raise RuntimeError("CUDA out of memory; retry a shorter clip or a GPU with more VRAM")
                    if "More than one face" in text:
                        raise RuntimeError("Multiple faces detected; use a single-face reference")
                    if "Face not detected" in text:
                        raise RuntimeError("Face detection failed; use a clear, unobstructed face")
                    raise RuntimeError(
                        "LatentSync inference failed; see inference log in local job diagnostics"
                    )
            finally:
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGTERM)
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid, signal.SIGKILL)
                        process.wait(timeout=10)
        on_tick(telemetry())
        return {
            "inference_seconds": time.monotonic() - start,
            "peak_vram_mb": peak,
            "log": log_path.read_text(errors="replace")[-20000:],
        }
