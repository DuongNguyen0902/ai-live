from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

PRESETS = {
    "Economy": (20, 1.5),
    "Balanced": (25, 1.5),
    "Quality": (30, 1.5),
    "Lip-Sync Priority": (30, 2.0),
    "High Quality": (40, 2.0),
    "Experimental": (50, 2.5),
}
DEMO_SCRIPT = (
    "Xin chào mọi người. Hôm nay mình sẽ giới thiệu đến các bạn một sản phẩm rất tiện lợi, "
    "phù hợp với nhu cầu sử dụng hằng ngày. Sản phẩm có thiết kế nhỏ gọn, màu sắc đẹp và mức giá "
    "chỉ từ hai trăm chín mươi chín nghìn đồng. Các bạn hãy cùng mình khám phá những tính năng "
    "nổi bật ngay sau đây nhé!"
)
BENCHMARK_SCRIPT = (
    "Ba mẹ mua một bộ bàn màu bạc. Bốn bạn mang một món quà. Minh muốn uống một ly nước. "
    "Hôm nay, cửa hàng có ưu đãi đặc biệt với mức giá một triệu hai trăm nghìn đồng."
)


class RenderRequest(BaseModel):
    name: str = Field(default="Video mới", min_length=1, max_length=160)
    video_id: UUID
    audio_id: UUID
    preset: str = "Quality"
    # Policy limits are deliberately narrower than upstream's unrestricted argparse types.
    steps: int | None = Field(default=None, ge=1, le=50)
    guidance: float | None = Field(default=None, ge=1, le=2.5, allow_inf_nan=False)
    seed: int = Field(default=1247, ge=0, le=2147483647)
    hourly_price: float = Field(default=0.5, ge=0, le=1000, allow_inf_nan=False)
    output_preset: Literal["Original", "720p", "1080p landscape", "1080p portrait"] = "Original"
    duration_strategy: Literal["reject", "loop"] = "reject"
    ai_label: bool = False
    rights_confirmed: bool

    @model_validator(mode="after")
    def validate_request(self):
        if self.preset not in PRESETS:
            raise ValueError("Unknown quality preset")
        if not self.rights_confirmed:
            raise ValueError("Xác nhận quyền sử dụng khuôn mặt và giọng nói")
        self.steps = self.steps if self.steps is not None else PRESETS[self.preset][0]
        self.guidance = self.guidance if self.guidance is not None else PRESETS[self.preset][1]
        return self


class BenchmarkRequest(RenderRequest):
    presets: list[str] = Field(min_length=1, max_length=6)
    musetalk_id: UUID | None = None
    baseline_confirmed: bool = False

    @model_validator(mode="after")
    def validate_benchmark(self):
        if len(set(self.presets)) != len(self.presets) or any(p not in PRESETS for p in self.presets):
            raise ValueError("Choose distinct supported presets")
        if self.musetalk_id and not self.baseline_confirmed:
            raise ValueError("Confirm MuseTalk used the same reference video and audio")
        return self


class TTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    voice: Literal["vi-VN-HoaiMyNeural", "vi-VN-NamMinhNeural"] = "vi-VN-HoaiMyNeural"
    speed: int = Field(default=0, ge=-30, le=30)
    network_consent: bool
    rights_confirmed: bool

    @model_validator(mode="after")
    def check_consent(self):
        if not self.network_consent or not self.rights_confirmed:
            raise ValueError("Cần đồng ý gửi văn bản đến nhà cung cấp TTS và xác nhận quyền sử dụng")
        if not self.text.strip():
            raise ValueError("Script is empty")
        return self


class QualityRequest(BaseModel):
    job_id: UUID | None = None
    benchmark_result_id: UUID | None = None
    scores: dict[str, int]
    notes: str = Field(default="", max_length=3000)

    @model_validator(mode="after")
    def check_scores(self):
        keys = {
            "vietnamese_lipsync",
            "mouth_naturalness",
            "teeth_quality",
            "identity",
            "temporal_consistency",
            "preservation",
            "overall",
        }
        if set(self.scores) != keys or any(not 1 <= v <= 10 for v in self.scores.values()):
            raise ValueError("Provide all seven review scores from 1 to 10")
        if (self.job_id is None) == (self.benchmark_result_id is None):
            raise ValueError("Specify exactly one review target")
        return self


class SettingsPatch(BaseModel):
    gpu_hourly_price: float | None = Field(default=None, ge=0, le=1000, allow_inf_nan=False)
    tts_provider: Literal["disabled", "edge", "external"] | None = None


class APIError(BaseModel):
    code: str
    message: str


class AssetResponse(BaseModel):
    id: str
    kind: str
    name: str
    size_bytes: int
    metadata: dict
    url: str
    thumbnail_url: str | None
    rights_confirmed: bool
    created_at: str


class JobResponse(BaseModel):
    id: str
    name: str
    state: str
    created_at: str
    started_at: str | None
    finished_at: str | None
    error: str | None
    video_id: str
    audio_id: str
    config: dict
    output: dict | None
    inference_seconds: float | None
    total_seconds: float | None
    peak_vram_mb: float | None
    cost: dict
    queue_position: int | None
    benchmark_id: str | None
    progress: None = None
    eta_seconds: float | None = None
