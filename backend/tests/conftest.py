import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.config import settings
from backend.app.db import Base, get_db
from backend.app.main import app
from backend.app.services.media import ffmpeg


@pytest.fixture
def context(tmp_path, monkeypatch):
    test_url = os.environ.get("TEST_DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    engine = create_engine(
        test_url, connect_args={"check_same_thread": False} if test_url.startswith("sqlite") else {}
    )
    if not test_url.startswith("sqlite"):
        Base.metadata.drop_all(engine)
    from sqlalchemy import event

    @event.listens_for(engine, "connect")
    def pragmas(conn, _):
        if test_url.startswith("sqlite"):
            conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(settings, "storage_root", tmp_path / "storage")
    monkeypatch.setattr(settings, "checkpoint_root", tmp_path / "models")
    monkeypatch.setattr(settings, "min_free_disk_mb", 1)
    monkeypatch.setattr(settings, "cpu_only", True)
    monkeypatch.setattr(settings, "tts_provider", "disabled")
    monkeypatch.setattr(settings, "redis_url", "redis://127.0.0.1:16379/0")

    def database():
        with sessions() as db:
            yield db

    app.dependency_overrides[get_db] = database
    from worker import worker

    monkeypatch.setattr(worker, "SessionLocal", sessions)
    with TestClient(app) as client:
        yield client, sessions, tmp_path
    app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture(scope="session")
def media_files(tmp_path_factory):
    folder = tmp_path_factory.mktemp("synthetic-media")
    video, audio = folder / "video.mp4", folder / "audio.wav"
    ffmpeg(
        "-f",
        "lavfi",
        "-i",
        "color=c=0xaccbdd:s=320x240:r=25:d=3",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:sample_rate=44100:duration=3",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-shortest",
        video,
    )
    ffmpeg("-f", "lavfi", "-i", "sine=frequency=660:sample_rate=44100:duration=1.1", "-ac", "2", audio)
    return video, audio


@pytest.fixture
def uploaded(context, media_files):
    client, sessions, folder = context
    result = []
    for kind, path in zip(("video", "audio"), media_files):
        response = client.post(
            f"/api/v1/assets/{kind}",
            files={"file": (path.name, path.read_bytes())},
            data={"rights_confirmed": "true"},
        )
        assert response.status_code == 201, response.text
        result.append(response.json())
    return (*result, client, sessions, folder)
