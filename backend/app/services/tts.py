import asyncio
import re
import unicodedata
from abc import ABC, abstractmethod

import httpx
from num2words import num2words

from ..config import settings


def normalize(text):
    text = unicodedata.normalize("NFC", text).strip()
    text = re.sub(
        r"(?:ngày\s+)?(\d{1,2})/(\d{1,2})/(\d{4})",
        lambda m: f"ngày {num2words(int(m[1]), lang='vi')} tháng "
        f"{num2words(int(m[2]), lang='vi')} năm {num2words(int(m[3]), lang='vi')}",
        text,
    )
    text = re.sub(
        r"\b\d{1,3}(?:[.,]\d{3})+(?:\s*(?:₫|đ|VND|vnđ))?",
        lambda m: num2words(int(re.sub(r"\D", "", m[0])), lang="vi")
        + (" đồng" if re.search(r"₫|đ|VND", m[0], re.I) else ""),
        text,
    )
    text = re.sub(
        r"\b(\d+)\s*(?:₫|VND|vnđ|đ)\b", lambda m: num2words(int(m[1]), lang="vi") + " đồng", text, flags=re.I
    )
    text = re.sub(r"\b\d+\b", lambda m: num2words(int(m[0]), lang="vi"), text)
    for word, expanded in {
        "TP.HCM": "Thành phố Hồ Chí Minh",
        "TP. HCM": "Thành phố Hồ Chí Minh",
        "VNĐ": "đồng",
        "VND": "đồng",
        "kg": "ki lô gam",
        "km": "ki lô mét",
    }.items():
        text = text.replace(word, expanded)
    text = text.replace("…", "...").replace(";", ",")
    return re.sub(r"\s+", " ", text)


class TTSProvider(ABC):
    @abstractmethod
    async def synthesize(self, text, voice, speed, target):
        raise NotImplementedError


class EdgeDemoTTS(TTSProvider):
    async def synthesize(self, text, voice, speed, target):
        import aiohttp
        import edge_tts

        # A closed stream can leave a partial MP3. Restart synthesis from scratch;
        # retrying the HTTP render endpoint itself could create duplicate jobs.
        transient = (
            edge_tts.exceptions.ConnectionClosedBeforeAudio,
            edge_tts.exceptions.NoAudioReceived,
            aiohttp.ClientConnectionError,
            asyncio.TimeoutError,
        )
        for attempt in range(3):
            try:
                await edge_tts.Communicate(text, voice, rate=f"{speed:+d}%").save(str(target))
                return
            except transient:
                target.unlink(missing_ok=True)
                if attempt == 2:
                    raise
                await asyncio.sleep(attempt + 1)


class ExternalTTS(TTSProvider):
    async def synthesize(self, text, voice, speed, target):
        # Contract: POST JSON; response must be raw WAV/MP3/M4A, never a remote media URL.
        if not settings.external_tts_url.startswith("https://"):
            raise ValueError("External TTS requires an administrator-configured HTTPS URL")
        async with httpx.AsyncClient(timeout=90, follow_redirects=False) as client:
            async with client.stream(
                "POST",
                settings.external_tts_url,
                headers={"Authorization": f"Bearer {settings.external_tts_key}"},
                json={"text": text, "voice": voice, "speed": speed},
            ) as resp:
                resp.raise_for_status()
                size = 0
                with target.open("wb") as file:
                    async for chunk in resp.aiter_bytes():
                        size += len(chunk)
                        if size > settings.max_upload_mb * 1024**2:
                            raise ValueError("TTS output exceeds size limit")
                        file.write(chunk)


def provider(name):
    if name == "edge":
        return EdgeDemoTTS()
    if name == "external":
        return ExternalTTS()
    raise ValueError("TTS chưa bật. Vào Cài đặt hoặc tải audio có sẵn")
