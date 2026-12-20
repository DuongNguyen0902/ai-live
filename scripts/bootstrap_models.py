"""Pinned downloads only; never calls upstream setup_env.sh."""

import argparse
import io
import json
import os
import tarfile
import urllib.request
from pathlib import Path

from backend.app.config import settings
from engines.latentsync.config import manifest, manifest_hash, sha256

PATCH_VERSION = 1


def patch_face_detection(target):
    image = target / "latentsync/utils/image_processor.py"
    text = replace_once(
        image.read_text(),
        "import face_alignment\n",
        "import face_alignment\nfrom engines.latentsync.face_detection import single_face_landmarks\n",
    )
    text = replace_once(
        text,
        "detected_faces = self.fa.get_landmarks(image)",
        "detected_faces = single_face_landmarks(self.fa, image)",
    )
    image.write_text(text)


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError("Pinned upstream patch no longer matches")
    return text.replace(old, new, 1)


def patch_source(target):
    # The official 1.6 checkpoint uses the same architecture at 512px.
    config = target / manifest()["config"]
    config.write_text(replace_once(config.read_text(), "resolution: 256", "resolution: 512"))
    inference = target / "scripts/inference.py"
    text = inference.read_text()
    text = replace_once(
        text,
        'AutoencoderKL.from_pretrained("stabilityai/sd-vae-ft-mse", torch_dtype=dtype)',
        'AutoencoderKL.from_pretrained(os.environ["STUDIO_VAE_PATH"], torch_dtype=dtype, local_files_only=True)',
    )
    inference.write_text(text)
    image = target / "latentsync/utils/image_processor.py"
    image.write_text(
        replace_once(image.read_text(), "allow_multi_faces: bool = True", "allow_multi_faces: bool = False")
    )
    patch_face_detection(target)
    util = target / "latentsync/utils/util.py"
    text = util.read_text()
    text = replace_once(
        text,
        "subprocess.run(command, shell=True)",
        'subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-nostdin", "-i", video_path, '
        '"-r", "25", "-crf", "18", os.path.join(temp_dir, "video.mp4")], check=True)',
    )
    util.write_text(text)
    pipeline = target / "latentsync/pipelines/lipsync_pipeline.py"
    pipeline.write_text(
        replace_once(
            pipeline.read_text(),
            "subprocess.run(command, shell=True)",
            'subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-nostdin", "-i", '
            'os.path.join(temp_dir, "video.mp4"), "-i", os.path.join(temp_dir, "audio.wav"), '
            '"-c:v", "libx264", "-c:a", "aac", "-q:v", "0", "-q:a", "0", video_out_path], check=True)',
        )
    )


def source(target):
    m = manifest()
    marker = target / ".source.json"
    if marker.exists():
        receipt = json.loads(marker.read_text())
        config = target / m["config"]
        legacy_config = sha256(config) == m["config_sha256"]
        verify_source(target, expected_resolution=256 if legacy_config else None, allow_legacy=True)
        if legacy_config:
            # Upgrade a verified 1.5 installation without replacing its runtime.
            config.write_text(replace_once(config.read_text(), "resolution: 256", "resolution: 512"))
        if receipt.get("patch_version") is None:
            patch_face_detection(target)
        receipt = {
            "revision": m["source_revision"],
            "patch_version": PATCH_VERSION,
            "files": {p: sha256(target / p) for p in m["source_files"]},
        }
        marker.write_text(json.dumps(receipt))
        verify_source(target)
        return
    request = urllib.request.Request(
        f"{m['source_repository']}/archive/{m['source_revision']}.tar.gz",
        headers={"User-Agent": "AI-Video-Studio"},
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        raw = response.read(30 * 1024**2)
    target.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
        for member in tar.getmembers():
            rel = "/".join(Path(member.name).parts[1:])
            if rel not in m["source_files"] or not member.isfile():
                continue
            dst = target / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(tar.extractfile(member).read())
    for rel, digest in m["source_files"].items():
        if sha256(target / rel) != digest:
            raise RuntimeError(f"Source integrity mismatch: {rel}")
    patch_source(target)
    receipt = {
        "revision": m["source_revision"],
        "patch_version": PATCH_VERSION,
        "files": {p: sha256(target / p) for p in m["source_files"]},
    }
    marker.write_text(json.dumps(receipt))
    verify_source(target)


def verify_source(target, *, expected_resolution=None, allow_legacy=False):
    m = manifest()
    receipt = json.loads((target / ".source.json").read_text())
    if receipt.get("patch_version") != PATCH_VERSION and not (
        allow_legacy and receipt.get("patch_version") is None
    ):
        raise RuntimeError("Runtime patches changed; rerun scripts.bootstrap_models before rendering")
    if receipt["revision"] != m["source_revision"] or set(receipt["files"]) != set(m["source_files"]):
        raise RuntimeError("Wrong source revision")
    # Derive expected patched hashes from immutable source at installation, then guard changes on startup.
    for rel, digest in receipt["files"].items():
        if sha256(target / rel) != digest:
            raise RuntimeError(f"Upstream code modified after install: {rel}")
    import yaml

    config = yaml.safe_load((target / m["config"]).read_text())
    resolution = m["face_resolution"] if expected_resolution is None else expected_resolution
    if config["data"]["resolution"] != resolution or config["model"]["cross_attention_dim"] != 384:
        raise RuntimeError("Expected LatentSync 1.6 512px config")


def models(root):
    from huggingface_hub import hf_hub_download

    root.mkdir(parents=True, exist_ok=True)
    receipt = {"manifest_sha256": manifest_hash(), "files": {}}
    for asset in manifest()["assets"]:
        dst = root / asset["path"]
        if not dst.exists() or dst.stat().st_size != asset["size"] or sha256(dst) != asset["sha256"]:
            # HF cache resumes interrupted downloads and downloads atomically to local_dir.
            local = root / ("vae" if asset["path"].startswith("vae/") else "")
            cache_file = hf_hub_download(
                repo_id=asset["repository"],
                filename=asset["file"],
                revision=asset["revision"],
                local_dir=local,
                force_download=dst.exists(),
            )
            if Path(cache_file).resolve() != dst.resolve():
                raise RuntimeError("Unexpected download location")
        if dst.stat().st_size != asset["size"] or sha256(dst) != asset["sha256"]:
            raise RuntimeError(f"Checkpoint integrity mismatch: {asset['path']}")
        stat = dst.stat()
        receipt["files"][asset["path"]] = {"size": stat.st_size, "mtime_ns": stat.st_mtime_ns}
        print("VERIFIED", asset["path"], flush=True)
    temporary = root / ".verified.tmp"
    temporary.write_text(json.dumps(receipt))
    temporary.replace(root / ".verified.json")


def link_face_cache(root):
    cache = Path(os.environ.get("TORCH_HOME", str(Path.home() / ".cache/torch"))) / "hub/checkpoints"
    cache.mkdir(parents=True, exist_ok=True)
    for filename in ["2DFAN4-cd938726ad.zip", "s3fd-619a316812.pth"]:
        dst = cache / filename
        if dst.is_symlink():
            dst.unlink()
        if not dst.exists():
            dst.symlink_to((root / "auxiliary" / filename).resolve())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-only", action="store_true")
    args = parser.parse_args()
    source(settings.upstream_root)
    if not args.source_only:
        models(settings.checkpoint_root)
        link_face_cache(settings.checkpoint_root)
