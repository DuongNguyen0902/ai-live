import asyncio
from unittest.mock import AsyncMock

import edge_tts
import pytest

from backend.app.services.tts import EdgeDemoTTS


@pytest.mark.asyncio
async def test_retry_discards_partial_audio_and_restarts_synthesis(tmp_path, monkeypatch):
    target = tmp_path / "speech.mp3"
    calls = []

    async def save(self, filename):
        calls.append(self)
        if len(calls) == 1:
            target.write_bytes(b"partial")
            raise edge_tts.exceptions.ConnectionClosedBeforeAudio("closed")
        assert not target.exists()
        target.write_bytes(b"complete")

    monkeypatch.setattr(edge_tts.Communicate, "save", save)
    monkeypatch.setattr(asyncio, "sleep", AsyncMock())
    await EdgeDemoTTS().synthesize("Xin chào", "vi-VN-NamMinhNeural", 0, target)
    assert target.read_bytes() == b"complete"
    assert len(calls) == 2 and calls[0] is not calls[1]


@pytest.mark.asyncio
async def test_retry_is_bounded_and_removes_failed_output(tmp_path, monkeypatch):
    target = tmp_path / "speech.mp3"

    async def save(filename):
        target.write_bytes(b"partial")
        raise edge_tts.exceptions.NoAudioReceived("unavailable")

    mocked = AsyncMock(side_effect=save)
    monkeypatch.setattr(edge_tts.Communicate, "save", mocked)
    monkeypatch.setattr(asyncio, "sleep", AsyncMock())
    with pytest.raises(edge_tts.exceptions.NoAudioReceived):
        await EdgeDemoTTS().synthesize("Xin chào", "vi-VN-NamMinhNeural", 0, target)
    assert mocked.await_count == 3
    assert not target.exists()
