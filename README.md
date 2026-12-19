# AI Video Studio — LatentSync 1.6

Ứng dụng POC self-hosted để thử khẩu hình tiếng Việt trên cùng video/audio với
MuseTalk. Next.js + FastAPI + PostgreSQL + Redis/Celery + FFmpeg; một GPU,
một người vận hành. Giao diện tiếng Việt, Glacier Blue.

**Trạng thái:** phần ứng dụng/CPU đã được kiểm thử. Render LatentSync thật và
container GPU **chưa được nghiệm thu** trong workspace không có GPU/Docker.
Xem [TEST_REPORT.md](TEST_REPORT.md) trước khi coi đây là bản GPU đã xác minh.
Cấu hình và checkpoint được ghim cho LatentSync 1.6; CPU mode không tải weights hoặc chạy inference.

## Chạy trên máy chủ NVIDIA

Cần Docker Engine, Compose v2, NVIDIA driver hỗ trợ CUDA 12.1 và NVIDIA
Container Toolkit. Không cần tự cài Python/CUDA trong container hoặc tự tải
checkpoint. Cấu hình tham chiếu: RTX 3090 24 GB, 8 vCPU, RAM 32 GB, SSD trống
100 GB, Ubuntu 22.04. Các GPU khác chưa được xác minh.

```bash
git clone git@github.com:DuongNguyen0902/ai-live.git
cd ai-live
bash setup.sh
```

Nếu nhận bản ZIP: giải nén folder `ai-video-studio`, mở Terminal trong folder đó và chạy `bash setup.sh` (hoặc `bash setup.sh --cpu` khi chưa có GPU).

Mở **http://localhost:3000**. Lần đầu cần mạng để build image và tải khoảng
5,7 GB checkpoint, VAE và face models; Docker/dependencies còn cần thêm dung
lượng. Download có revision cố định, kiểm SHA-256 và lưu vào volume bền vững.

```bash
bash start.sh       # các lần tiếp theo
bash doctor.sh      # kiểm tra trạng thái thực tế
bash stop.sh        # dừng, giữ nguyên dữ liệu
```

`setup.sh` tạo mật khẩu PostgreSQL ngẫu nhiên trong `.env` và không tự thay đổi
driver/toolkit trên host. Xem [GPU_SETUP.md](GPU_SETUP.md) nếu thiếu điều kiện.

## Thử ứng dụng khi chưa có GPU

```bash
bash setup.sh --cpu
```

Upload, nghe audio, cài đặt, thư viện và API vẫn hoạt động. Render/benchmark
không nhận job khi GPU hoặc checkpoint chưa sẵn sàng. Chuyển sang máy có GPU:

```bash
bash setup.sh --gpu
```

## Cách thử

1. Xác nhận bạn có quyền sử dụng khuôn mặt, video và giọng nói.
2. Tải video mẫu rõ mặt, một người, không che miệng; MP4/MOV/WebM, tối đa 1080p.
3. Tải WAV/MP3/M4A, hoặc bật TTS trong Cài đặt rồi nhập kịch bản. Nghe thử trước.
4. Chọn **Quality** (30 steps, guidance 1.5, seed 1247), nhấn **Tạo video**.
5. Xem song song, tải MP4, chấm chất lượng thủ công và xem chi phí GPU.
6. Sang Benchmark, chạy **Quality** và **Lip-Sync Priority** lần lượt. Có thể
   import video MuseTalk cùng nguồn để đối chứng; xuất CSV/JSON.

Mặc định audio tối đa 30 giây. Video ngắn hơn audio sẽ bị từ chối; bạn phải
chọn lặp video rõ ràng nếu muốn lặp. Ảnh người thật mẫu không được phân phối.
Độ phân giải xử lý khuôn mặt là **512px**, khác kích thước MP4 xuất.

## Máy chủ từ xa / Desktop Mac

```bash
ssh -L 3000:127.0.0.1:3000 -L 8000:127.0.0.1:8000 user@gpu-server
```

Mở localhost trên máy cá nhân. Các cổng Docker chỉ bind 127.0.0.1; không mở
trực tiếp ứng dụng một người dùng ra Internet.

Để lấy code ra Desktop trên Mac của bạn:

```bash
git clone git@github.com:DuongNguyen0902/ai-live.git ~/Desktop/ai-live
```

## Chạy CPU trên Mac không Docker

Sau khi cài dependencies bằng Python 3.12 và `npm --prefix frontend ci`:

```bash
bash scripts/dev-cpu.sh
```

Mở http://localhost:3000. Script chạy FastAPI cổng 8000 và Next.js cổng 3000,
dùng SQLite `studio.db`, giữ `.env` hiện có, không cần Redis/worker hoặc weights.
Log ở `logs/backend-cpu.log` và `logs/frontend-cpu.log`; Ctrl+C dừng cả hai.
Xác nhận quyền sử dụng nội dung trên UI để bật các nút upload.

## Kiểm thử và phát triển không Docker

Yêu cầu Python 3.10+ (CPU test tại workspace dùng 3.12), Node 22, FFmpeg/FFprobe.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements-dev.txt
python -m alembic -c backend/alembic.ini upgrade head
npm --prefix frontend ci
npm --prefix frontend exec -- playwright install chromium
python -m pytest backend/tests tests/gpu -q
npm --prefix frontend test
NEXT_TELEMETRY_DISABLED=1 npm --prefix frontend run build
STUDIO_PYTHON=.venv/bin/python bash scripts/test-browser.sh
```

Backend: `python -m uvicorn backend.app.main:app --reload`.
Frontend: `npm --prefix frontend run dev`.
Mặc định ngoài Docker dùng SQLite để phát triển; triển khai dùng PostgreSQL.
Các tiến trình backend, frontend và browser test phải truy cập được cùng mạng.

## Tài liệu

- [ARCHITECTURE.md](ARCHITECTURE.md), [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md)
- [MODEL_SETUP.md](MODEL_SETUP.md), [GPU_SETUP.md](GPU_SETUP.md)
- [API_DOCUMENTATION.md](API_DOCUMENTATION.md)
- [BENCHMARK_GUIDE.md](BENCHMARK_GUIDE.md), [TEST_REPORT.md](TEST_REPORT.md)
- [TROUBLESHOOTING.md](TROUBLESHOOTING.md), [HANDOVER.md](HANDOVER.md)
- [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)

TTS Edge là lựa chọn demo qua mạng, mặc định tắt. Provider ngoài chỉ nhận văn
bản sau khi đồng ý; media không tự tải đến bên thứ ba. Chất lượng tiếng Việt,
quyền thương mại của toàn bộ chuỗi model và hiệu năng GPU chưa được khẳng định.
