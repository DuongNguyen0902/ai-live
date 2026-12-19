# Bàn giao AI Video Studio

## Đã triển khai

- Năm màn hình tiếng Việt: Studio, Thư viện video, Benchmark, GPU Monitor, Cài đặt.
- Upload/preview/download video/audio, metadata, sampled face precheck, file limits,
  consent, normalized H.264/25 FPS và WAV 16 kHz mono.
- Kịch bản demo Việt, phát âm benchmark, giọng nam/nữ Edge demo tùy bật, adapter
  HTTPS TTS ngoài, preview trước render. Audio upload luôn là fallback.
- API v1/OpenAPI, PostgreSQL models/Alembic, persistent media, UTC/UUID/index/FK.
- Celery worker nền, Redis queue/lease, CAS claim/state, cancel, heartbeat,
  failure/interruption recovery, log/telemetry thật. Một GPU, một job tại một lúc.
- Adapter dùng checkpoint ByteDance 1.6 với runtime đã ghim và config 512px;
  bootstrap source/model/VAE/face assets tự động, revision/hash cố định, không train.
- Chống cắt speech do upstream xử lý nhóm 16 frame; postprocess MP4 đủ audio,
  kiểm decode/duration/stream, tùy output/AI label.
- Thư viện: trạng thái/thumbnail/time/VRAM/cost, compare, duplicate/re-render,
  download, filters và delete có xác nhận.
- Benchmark nhiều profile theo hàng đợi, MuseTalk import xác nhận cùng nguồn,
  playback song song, human review, CSV/JSON, dữ liệu thiếu để N/A.
- GPU cost/RTF/cost-per-minute và per-hour projection; estimate trước render chỉ
  sau ít nhất 3 job đủ tương đương; không có phần trăm progress hoặc điểm SyncNet giả.
- Dockerfiles/Compose CPU+GPU, setup/start/stop/doctor/download/smoke scripts,
  hướng dẫn SSH tunnel và bộ kiểm thử CPU/service/GPU tách biệt.

## Phiên bản chính

| Thành phần | Pin |
|---|---|
| Next / React | 16.5.3 / 19.3.1 |
| TypeScript / Tailwind | 5.8.3 / 4.1.5 |
| FastAPI / SQLAlchemy / Alembic | 0.115.12 / 2.0.40 / 1.15.2 |
| Celery | 5.5.2 |
| Production DB / queue image | PostgreSQL 16.9 / Redis 7.4.3 |
| Container Python | 3.10 (CPU base 3.10.16, GPU Ubuntu 22.04 distro 3.10) |
| GPU torch / torchvision / CUDA image | 2.4.1 / 0.19.1 / 12.1.1 cuDNN8 |
| diffusers / transformers | 0.32.2 / 4.48.0 |
| Model | LatentSync 1.6, face processing 512px |
| Source / checkpoint / VAE revisions | Xem MODEL_SETUP.md và model_manifest.json |

Backend top-level dependencies pin trong requirements; frontend transitive
lockfile được commit. CPU transitive snapshot có trong docs. GPU inference
requirements là import closure của source pinned, loại training/Gradio; có vài
pin điều chỉnh để dùng VAE local/safetensors và tránh OpenCV/NumPy/JAX xung đột.
Build/runtime GPU vẫn phải được kiểm trên host thật; không tuyên bố đã resolve
môi trường GPU trong phiên làm việc này.

## Lệnh vận hành

```bash
bash setup.sh          # mặc định GPU, tạo config/build/tải model/khởi động
bash setup.sh --cpu    # ứng dụng dev không render
bash setup.sh --gpu    # chuyển mode và setup GPU
bash start.sh
bash stop.sh
bash doctor.sh
```

UI http://localhost:3000, OpenAPI http://localhost:8000/docs. Host prerequisites
và RTX 3090 tham chiếu trong GPU_SETUP.md. Không cần thêm code ứng dụng trước
khi chạy thử GPU, nhưng cần hoàn thành **GPU acceptance gate**.

`.env.example` liệt kê config: CPU_ONLY, FRONTEND_PORT/BACKEND_PORT, password
PostgreSQL, giá GPU, giới hạn media/disk/timeouts, TTS_PROVIDER và optional
EXTERNAL_TTS_URL/KEY. Không commit .env. Các volume Docker lưu bền DB, media,
models, Redis. Một người vận hành, không có authentication/multi-tenant.

## Kiểm thử và hạn chế còn lại

TEST_REPORT.md ghi đúng test đã chạy và skipped. GPU acceptance **PENDING**:
không có Docker daemon/NVIDIA GPU/media khuôn mặt được phép ở workspace.
Source pin/hash/config/CLI đã kiểm trực tiếp; model outputs chưa được kiểm.

- Chưa chứng minh LatentSync tốt hơn MuseTalk cho tiếng Việt, chưa có benchmark
  GPU/cost thật hay số đo SyncNet. Benchmark matrix chỉ điền số thực khi có.
- Progress là stage và elapsed; inference không xuất global percentage đáng tin.
  ETA có thể N/A. Model load lại mỗi job nên latency gồm cold-load.
- Haar chỉ sampled precheck; GPU alignment mới kiểm mọi frame. Không có metric
  tự động chứng minh identity/body preservation; cần human review.
- Timestamp validation dựa trên duration stream và full decode, không đo nội dung
  AV offset hay mọi frame timestamp anomaly. Không trình bày là chuẩn khẩu hình.
- Cần mạng cho lần build/model download đầu; optional TTS phụ thuộc provider ngoài
  và terms. Chưa nghiệm thu online TTS; dùng audio sẵn để đánh giá model công bằng.
- Không có livestream/RTMP/publishing tự động; không sửa hoặc xóa hệ thống MuseTalk.
- License source không tự xác nhận quyền weights/face models/TTS. Xem notices.

## Nghiệm thu tiếp theo trên GPU

Chạy setup → doctor → smoke với 5–10s authorized input → Pytest 5s/30s/sequential
→ browser real render/download → Benchmark Quality/Lip-Sync + MuseTalk → human
review → lưu JSON/CSV. Ghi GPU/driver/runtime, độ dài input, thời gian, VRAM,
output decode và giá thuê thực. Chỉ sau đó cập nhật GPU gate.
