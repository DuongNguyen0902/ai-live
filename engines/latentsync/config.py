import hashlib
import json
from pathlib import Path

MANIFEST_PATH = Path(__file__).with_name("model_manifest.json")


def manifest():
    return json.loads(MANIFEST_PATH.read_text())


def manifest_hash():
    return hashlib.sha256(MANIFEST_PATH.read_bytes()).hexdigest()


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024**2), b""):
            h.update(chunk)
    return h.hexdigest()


def checkpoint_health(root):
    m = manifest()
    errors = []
    try:
        receipt = json.loads((root / ".verified.json").read_text())
        if receipt.get("manifest_sha256") != manifest_hash():
            errors.append("Model manifest changed; rerun download_models.sh")
        for asset in m["assets"]:
            p = root / asset["path"]
            stat = p.stat()
            saved = receipt.get("files", {}).get(asset["path"], {})
            if stat.st_size != asset["size"] or saved != {"size": stat.st_size, "mtime_ns": stat.st_mtime_ns}:
                errors.append(f"Unverified asset: {asset['path']}")
    except (OSError, ValueError):
        errors.append("Verified model assets missing; run download_models.sh")
    return {
        "name": m["name"],
        "version": m["version"],
        "face_resolution": m["face_resolution"],
        "repository": m["model_repository"],
        "revision": m["model_revision"],
        "source_revision": m["source_revision"],
        "ready": not errors,
        "errors": errors,
        "integrity": "full SHA-256 at bootstrap; stat receipt checked during readiness",
    }
