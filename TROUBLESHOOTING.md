# Xử lý lỗi

Bắt đầu bằng `bash doctor.sh`. Xem `docker compose logs backend frontend`.
GPU worker: `docker compose -f docker-compose.yml -f docker-compose.gpu.yml logs worker`.

| Hiện tượng | Hướng xử lý |
|---|---|
| Không có Docker/Compose | Làm theo GPU_SETUP.md; installer không tự thay đổi host |
| GPU NOT CONNECTED | Kiểm tra nvidia-smi và GPU container; CPU mode cố ý khóa render |
| CUDA unavailable | Kiểm tra driver/runtime qua doctor, không chỉ nvidia-smi trên host |
| Worker offline | Xem log download/model/bootstrap; lần đầu có tải vài GB và hash |
| Model/chkpt missing/corrupt | `bash download_models.sh`, giữ mạng ổn định; dùng đúng checkpoint 1.6 trong manifest |
| Disk full | Giải phóng disk hoặc tăng volume; dọn output không cần, không xóa volume DB |
| No face / multiple faces | Chọn video một mặt rõ, không che, không quay đầu mạnh |
| Audio dài hơn video | Tải video dài hơn hoặc chủ động chọn lặp; speech không bị cắt ngầm |
| Upload rejected | H.264 MP4 1080p, 25 FPS; audio WAV/MP3/M4A tối đa clip limit |
| CUDA OOM | Retry clip ngắn trên GPU trống/VRAM cao hơn; giảm steps không đảm bảo giảm peak memory |
| Job interrupted | Heartbeat mất; kiểm tra worker rồi nhân bản cấu hình tạo job mới |
| TTS unavailable | Dùng audio upload; Edge phụ thuộc mạng/điều khoản ngoài; TTS mặc định tắt |
| Origin denied 403 | Truy cập http://localhost:3000 qua tunnel; kiểm ALLOWED_ORIGIN nếu dev ngoài Docker |
| Frontend mở nhưng API lỗi | Backend phải kết nối DB; xem /api/v1/health và migration logs |
| MP4 thiếu lời cuối | Job phải fail output duration validation; báo bug kèm input durations/config/log |
| Test browser connection refused | API/frontend/browser cần cùng network namespace; dùng scripts/test-browser.sh |

Chỉ chạy `docker compose down -v` khi thực sự muốn xóa toàn bộ DB, media và
checkpoint. `stop.sh` là cách dừng giữ dữ liệu.

App có chủ đích giới hạn một GPU (index 0) và một operator. Không scale worker
để tăng throughput trên cùng GPU. DB dùng CAS và GPU có Redis lease; mất lease
sẽ ngừng inference, không tiếp tục âm thầm chạy cạnh một worker khác.
