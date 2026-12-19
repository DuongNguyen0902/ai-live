from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")
    database_url: str = "sqlite:///./studio.db"
    redis_url: str = "redis://localhost:6379/0"
    storage_root: Path = ROOT / "storage"
    checkpoint_root: Path = ROOT / "checkpoints"
    upstream_root: Path = ROOT / "engines/latentsync/upstream"
    cpu_only: bool = True
    max_upload_mb: int = 250
    max_clip_seconds: int = 30
    max_reference_seconds: int = 180
    max_pixels: int = 2073600
    min_free_disk_mb: int = 2048
    allowed_origin: str = "http://localhost:3000"
    tts_provider: str = "disabled"
    external_tts_url: str = ""
    external_tts_key: str = ""
    gpu_hourly_price: float = 0.50
    worker_stale_seconds: int = 35
    render_timeout_seconds: int = 7200


settings = Settings()


def stored_path(relative: str) -> Path:
    root = settings.storage_root.resolve()
    target = (root / relative).resolve()
    if not target.is_relative_to(root) or target == root:
        raise ValueError("Invalid storage path")
    return target
