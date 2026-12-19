# Báo cáo kiểm thử

## Xác minh bản nâng 1.6 trên Mac CPU

- Backend: 28 passed, 4 GPU tests skipped.
- Frontend: 4 Vitest tests passed; TypeScript và Ruff passed.
- Runtime pinned: xác minh hash và patch resolution 512px thành công.
- HTTP backend health/model và frontend: 200; API model báo 1.6/512px.
- Mở UI localhost, kiểm tra Studio, Cài đặt CPU development và Thư viện.
- Chưa tải weights 1.6, chưa chạy GPU inference hoặc nghiệm thu GPU.
- Chạy lại local bằng `bash scripts/dev-cpu.sh`; log trong `logs/`.

## Kết quả lịch sử trước bản nâng 1.6

| Kiểm tra | Kết quả |
|---|---|
| Backend/API/media/pipeline trên SQLite | 26 passed |
| Backend suite trên PostgreSQL 17.12 | 25 passed (trước khi thêm test estimate riêng; core suite cùng mã nghiệp vụ) |
| PostgreSQL + Redis 8.0.2 + Celery worker thật | 1 passed |
| Vitest form/consent/eligibility/giá trị thiếu | 4 passed |
| Playwright Chromium: workflow CPU với API thật | passed |
| Playwright Chromium: mobile 390px không tràn ngang | passed |
| Next.js production build và TypeScript | passed |
| Ruff lint/format và bash syntax | passed |
| Docker Compose CPU/GPU config parse | passed với Compose 2.35.1 standalone |
| Pinned upstream source download, hash và patch verification | passed, 63 file runtime |
| Python dependency consistency | pip check passed |
| MediaPipe compatibility pin | Downloaded CPython 3.10 wheel 0.10.15 and checked dependency metadata; runtime pending |

Backend tests dùng video màu và sine audio tự sinh bằng FFmpeg, không dùng mặt
người thật. Pipeline CPU integration chỉ thay **inference boundary/model
readiness** bằng test double ở test code; FFmpeg, output decode, DB, HTTP, trạng
thái, chi phí, cancel/failure/retry-sequential và CSV/JSON thực thi thật.
Không có inference substitute trong production path.

Service integration khởi động Celery process thật và publish qua Redis thật,
kiểm heartbeat/API readiness, consume job và xác minh fail đúng khi không có
GPU. Không gọi đây là test render LatentSync thật.

Môi trường CPU: Python 3.12.16, Node 24.24.0, FFmpeg 7.1.6, Next 16.5.3, React 19.3.1,
Playwright 1.51.1/Chromium 134. Dependency snapshot trong
`docs/CPU_TEST_ENVIRONMENT.txt`; frontend lockfile được commit.
PostgreSQL/Redis chạy native không đặc quyền để kiểm thử, khác phiên bản image
triển khai PostgreSQL 16.9/Redis 7.4.3. Cần Docker acceptance riêng.

Một cảnh báo deprecation từ Starlette TestClient/AnyIO khi chạy Pytest không
làm test thất bại. Không có lỗi build hay test khả dụng còn treo khi bàn giao.

## Chưa chạy / không được coi là passed

| Gate | Trạng thái và lý do |
|---|---|
| Build/chạy Docker images end-to-end | Chưa chạy: không có Docker daemon trong workspace |
| Resolve/install toàn bộ GPU runtime | Chưa chạy image GPU; import checks nằm trong Dockerfile để fail khi build không tương thích |
| Tải/full-hash checkpoint 5,7 GB | Chưa tải: không có inference GPU để nghiệm thu; bootstrap/hash logic và metadata/source đã kiểm |
| CUDA allocation/checkpoint load/face alignment thật | Chưa chạy: không có NVIDIA GPU/PyTorch CUDA trong workspace |
| GPU Pytest: readiness, 5s, 30s, sequential | 4 skipped: chưa cung cấp GPU và media khuôn mặt/giọng nói được phép |
| Playwright full real render/download | 1 skipped: cùng điều kiện GPU/media chưa đáp ứng |
| OOM thực và recovery GPU | Không chủ động kích OOM; chỉ test error/cleanup boundary trên CPU |
| TTS online Edge/external | Chưa gọi dịch vụ ngoài; mặc định tắt, upload audio là fallback đã kiểm |
| SyncNet confidence/distance/offset | N/A; chưa xác minh runtime nên không xuất điểm |
| So sánh chất lượng MuseTalk/LatentSync tiếng Việt | Chưa có output GPU thật, chưa có human review thực |

**GPU acceptance: PENDING.** Repo là triển khai POC có kiểm thử CPU/service,
chưa được gọi là fully GPU-verified hoặc production-ready.

## Tái lập

```bash
python -m pytest backend/tests tests/gpu -q
npm --prefix frontend test
NEXT_TELEMETRY_DISABLED=1 npm --prefix frontend run build
STUDIO_PYTHON=.venv/bin/python bash scripts/test-browser.sh
ruff check backend worker scripts engines/latentsync/*.py tests/gpu tests/integration
```

PostgreSQL test dùng `TEST_DATABASE_URL` trỏ database **test có thể xóa**;
fixture sẽ drop/recreate application tables. Tuyệt đối không trỏ DB sản xuất.

Service test trên PostgreSQL/Redis đang chạy và DB test mới, rỗng:

```bash
CPU_ONLY=true STUDIO_SERVICE_TESTS=1 \
DATABASE_URL=postgresql+psycopg://USER:PASS@localhost:5432/studio_service_test \
REDIS_URL=redis://localhost:6379/15 \
python -m pytest tests/integration -v
```

Trên host NVIDIA, chạy setup, doctor rồi `smoke_test.sh` với input được phép,
sau đó `tests/gpu` và browser GPU acceptance như README của test. Chỉ cập nhật
GPU gate thành passed sau khi kiểm video thật và số đo thực.
