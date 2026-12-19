import pytest

from backend.app.config import settings, stored_path
from backend.app.models import MediaAsset


def test_startup_and_cpu_readiness(context):
    client, _, _ = context
    assert client.get("/api/v1/health").json()["database"] is True
    gpu = client.get("/api/v1/system/gpu").json()
    assert gpu["render_ready"] is False
    data = client.get("/api/v1/readiness").json()
    assert data["application_ready"] and not data["render_ready"]
    assert client.get("/api/v1/system/model").json()["version"] == "1.6"


def test_actual_upload_normalization_and_range_delivery(uploaded):
    video, audio, client, _, _ = uploaded
    assert video["metadata"]["width"] == 320
    assert video["metadata"]["fps"] == 25
    assert video["metadata"]["has_audio"] is True  # MuseTalk import must preserve baseline audio
    assert video["metadata"]["face_detection"]["single_face_rate"] == 0
    meta = client.get("/api/v1/assets/" + audio["id"]).json()["metadata"]
    assert meta["sample_rate"] == 16000 and meta["channels"] == 1
    result = client.get(audio["url"], headers={"Range": "bytes=0-31"})
    assert result.status_code == 206 and len(result.content) == 32
    assert client.get(video["thumbnail_url"]).status_code == 200
    assert client.get("/api/v1/assets?kind=audio").json()[0]["id"] == audio["id"]


@pytest.mark.parametrize(
    "kind,name,content,status",
    [
        ("video", "bad.mp4", b"this is not a video", 422),
        ("audio", "bad.wav", b"RIFFbad", 422),
        ("audio", "bad.exe", b"test", 415),
        ("video", "payload.m3u8", b"#EXTM3U\nhttp://internal/secret", 415),
    ],
)
def test_reject_bad_media(context, kind, name, content, status):
    client, sessions, _ = context
    result = client.post(
        "/api/v1/assets/" + kind, files={"file": (name, content)}, data={"rights_confirmed": "true"}
    )
    assert result.status_code == status
    assert "error" in result.json()
    assert client.get("/api/v1/assets").json() == []
    assert not list(settings.storage_root.rglob("source.*"))


def test_consent_required(context, media_files):
    client, _, _ = context
    response = client.post(
        "/api/v1/assets/video",
        files={"file": ("video.mp4", media_files[0].read_bytes())},
        data={"rights_confirmed": "false"},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "RIGHTS_REQUIRED"
    response = client.post(
        "/api/v1/tts/generate", json={"text": "Xin chào", "network_consent": False, "rights_confirmed": True}
    )
    assert response.status_code == 422


def test_no_gpu_cannot_fake_render(uploaded):
    video, audio, client, _, _ = uploaded
    result = client.post(
        "/api/v1/renders", json={"video_id": video["id"], "audio_id": audio["id"], "rights_confirmed": True}
    )
    assert result.status_code == 503
    assert result.json()["error"]["code"] == "GPU_NOT_READY"
    assert client.get("/api/v1/renders").json() == []


def test_custom_configuration_validation(uploaded):
    video, audio, client, _, _ = uploaded
    body = {"video_id": video["id"], "audio_id": audio["id"], "rights_confirmed": True}
    for patch in [
        {"steps": 51},
        {"guidance": 5},
        {"seed": -1},
        {"preset": "1.6"},
        {"rights_confirmed": False},
    ]:
        result = client.post("/api/v1/renders", json={**body, **patch})
        assert result.status_code == 422


def test_origin_size_and_path_protection(context, monkeypatch):
    client, _, _ = context
    assert (
        client.patch(
            "/api/v1/settings", json={"tts_provider": "edge"}, headers={"Origin": "https://attacker.example"}
        ).status_code
        == 403
    )
    response = client.post(
        "/api/v1/assets/video", content=b"a", headers={"Content-Length": str(300 * 1024**2)}
    )
    assert response.status_code == 413
    assert client.get("/api/v1/assets/not-a-uuid").status_code == 422
    for value in ["../.env", "/etc/passwd", "uploads/../../secret"]:
        with pytest.raises(ValueError):
            stored_path(value)


def test_settings_persist_and_hide_keys(context):
    client, _, _ = context
    response = client.patch("/api/v1/settings", json={"gpu_hourly_price": 0.75, "tts_provider": "edge"})
    assert response.status_code == 200
    assert client.get("/api/v1/settings").json()["gpu_hourly_price"] == 0.75
    assert "external_tts_key" not in response.text.lower()
    assert client.patch("/api/v1/settings", json={"gpu_hourly_price": -1}).status_code == 422
    assert client.get("/api/v1/tts/voices").json()["provider"] == "edge"


def test_disabled_tts_preserves_audio_fallback(uploaded):
    video, audio, client, _, _ = uploaded
    result = client.post(
        "/api/v1/tts/generate", json={"text": "Xin chào", "network_consent": True, "rights_confirmed": True}
    )
    assert result.status_code == 422
    assert client.get(audio["url"]).status_code == 200


def test_delete_asset_removes_only_owned_files(uploaded):
    video, audio, client, sessions, _ = uploaded
    with sessions() as db:
        path = stored_path(db.get(MediaAsset, audio["id"]).path)
    assert path.exists()
    assert client.delete("/api/v1/assets/" + audio["id"]).status_code == 204
    assert not path.exists()
    assert client.get(video["url"]).status_code == 200
