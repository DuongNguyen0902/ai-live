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
| No face / multiple faces | Chọn video một mặt rõ, không che, không quay đầu mạnh. SFD chỉ nhận detection confidence ≥0.9 và cạnh tối thiểu 40px; vẫn từ chối khi có nhiều mặt đáng tin cậy. Bộ lọc mới cần kiểm thử lại trên GPU |
| Audio dài hơn video | Tải video dài hơn hoặc chủ động chọn lặp; speech không bị cắt ngầm |
| Upload rejected | H.264/HEVC MP4/MOV/WebM tối đa 1080p; audio WAV/MP3/M4A tối đa clip limit |
| MOV lớn bị treo / lỗi sau khoảng 30 giây | Rebuild frontend để nhận `proxyClientMaxBodySize=251mb` và `proxyTimeout=600000`. Next mặc định chỉ clone 10MiB body và proxy timeout 30s. Backend vẫn giới hạn file 250MiB; nếu đổi `MAX_UPLOAD_MB`, cần điều chỉnh giới hạn frontend tương ứng |
| CUDA OOM | Retry clip ngắn trên GPU trống/VRAM cao hơn; giảm steps không đảm bảo giảm peak memory |
| Job interrupted | Heartbeat mất; kiểm tra worker rồi nhân bản cấu hình tạo job mới |
| TTS unavailable | Edge 7.4.2 tự thử tối đa 3 lần khi stream gián đoạn/không có audio và xóa file dở trước khi thử lại. Không retry lỗi quyền truy cập. Nếu dịch vụ vẫn lỗi, dùng audio upload; TTS mặc định tắt |
| Nút tạo giọng đọc bị khóa | Xem hướng dẫn dưới nút: tải cấu hình xong, bật provider trong Cài đặt, xác nhận quyền sử dụng ở đầu form, đồng ý gửi văn bản và nhập kịch bản |
| Origin denied 403 | Truy cập http://localhost:3000 qua tunnel; kiểm ALLOWED_ORIGIN nếu dev ngoài Docker |
| Failed to fetch / mất kết nối | Có thể SSH tunnel đã ngắt dù backend/DB vẫn chạy. Kiểm tra tunnel trước, sau đó `/api/v1/health`. Không tự gửi lại POST render khi chưa kiểm tra Thư viện vì có thể tạo trùng job |
| MP4 thiếu lời cuối | Job phải fail output duration validation; báo bug kèm input durations/config/log |
| Test browser connection refused | API/frontend/browser cần cùng network namespace; dùng scripts/test-browser.sh |

Chỉ chạy `docker compose down -v` khi thực sự muốn xóa toàn bộ DB, media và
checkpoint. `stop.sh` là cách dừng giữ dữ liệu.

App có chủ đích giới hạn một GPU (index 0) và một operator. Không scale worker
để tăng throughput trên cùng GPU. DB dùng CAS và GPU có Redis lease; mất lease
sẽ ngừng inference, không tiếp tục âm thầm chạy cạnh một worker khác.

Frontend giữ nội dung trong bộ nhớ trang khi mất kết nối và nạp lại cấu hình sau
khi kết nối phục hồi. Reload/đóng trang vẫn có thể làm mất nội dung chưa lưu.
