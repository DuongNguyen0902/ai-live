# Kiến trúc

```mermaid
flowchart TD
    UI["Next.js · localhost:3000"] --> API["FastAPI · API v1"]
    API --> DB["PostgreSQL · metadata"]
    API --> Queue["Redis · hàng đợi GPU"]
    Queue --> Worker["Celery · concurrency 1"]
    Worker --> Engine["LatentSync 1.6 adapter"]
    Worker --> DB
    Engine --> Files["Persistent local media / models"]
    API --> Files
```

- `frontend/src/components/studio.tsx`: năm màn hình chính và playback đồng bộ.
  Button dùng mẫu component shadcn/ui với Radix Slot, cva, Tailwind; không phụ
  thuộc dịch vụ UI ngoài. Next rewrites API về backend; URL trình duyệt cùng origin.
- `backend/app`: REST, SQLAlchemy, schema validation, bảo vệ upload, TTS,
  FFmpeg, cost estimates dựa trên dữ liệu thực. Không chạy inference trong API.
- `worker/worker.py`: Celery solo, một job cho GPU 0. Redis lock có lease/renew
  bảo vệ cả trường hợp vô tình khởi động thêm worker. CAS claim chống thực thi
  lại cùng job khi broker redeliver. Không tự retry một render đã bắt đầu.
- `engines/latentsync`: manifest, kiểm tra phiên bản, adapter chạy source chính
  thức trong subprocess độc lập. Process kết thúc giải phóng bộ nhớ CUDA.
- `scripts/bootstrap_models.py`: tải source/checkpoint cố định, kiểm integrity,
  áp dụng patch nhỏ có đối chiếu chính xác với source đã kiểm tra.
- Alembic chạy trước API, worker chờ API khỏe. PostgreSQL/Redis không publish cổng.

## Luồng media

Upload theo chunk có giới hạn → FFprobe kiểm nội dung thực → full decode →
video proxy H.264 25 FPS (giữ audio gốc nếu có), hoặc PCM 16 kHz mono → metadata
và thumbnail. Face Haar kiểm tối đa 12 mẫu để trợ giúp; không coi đây là chứng
minh mọi frame. GPU alignment chính thức kiểm tất cả frame render và từ chối
nhiều mặt nhờ patch explicit `allow_multi_faces=False`.

Worker lấy audio đã chuẩn hóa, cắt video theo thời lượng cần thiết hoặc lặp nếu
đã chọn, đệm audio/video đến các nhóm 16 frame cộng một nhóm an toàn. Inference
của source 1.5 làm tròn xuống nhóm 16; bước export lấy **toàn bộ audio gốc** và
cắt video về thời lượng lời thoại. Clip không đủ frame sẽ thất bại kiểm tra.
Không âm thầm cắt speech để khớp video.

FFmpeg xuất H.264/AAC/yuv420p/25 FPS/faststart. Preset khác khung hình dùng
letterbox, không kéo giãn. Kích thước lẻ làm tròn xuống số chẵn để dùng H.264.
Có thể thêm nhãn AI-generated nhìn thấy được.

## Job và phục hồi

`QUEUED → VALIDATING → PREPROCESSING → LOADING_MODEL → RENDERING →
POSTPROCESSING → VALIDATING_OUTPUT → COMPLETED`.
`GENERATING_AUDIO` được hỗ trợ trong state machine; TTS hiện tạo/preview riêng
trước khi xếp job nên pipeline render không đi qua trạng thái này.

Trạng thái kết thúc khác: FAILED, CANCELLED, INTERRUPTED. Hủy queued được ghi
ngay; hủy render sẽ dừng process group. Hủy khi FFmpeg đang chuẩn hóa được áp
dụng ở ranh giới stage kế tiếp. Heartbeat job và worker mỗi 5 giây. Job đang
chạy mất heartbeat quá ngưỡng được đánh dấu INTERRUPTED. Queued được redeliver
khi worker khởi động; operator tạo job mới để retry job đã gián đoạn.

Progress là stage + elapsed và queue position. Không có phần trăm giả. Log giữ
64 KB gần nhất trong DB, log inference riêng trong diagnostics trên volume.
ETA khi render chỉ có nếu ít nhất 3 job tương đương cùng GPU; trừ thời gian từ stage RENDERING khỏi runtime dự đoán. Thiếu dữ liệu trả N/A, không suy ra phần trăm hoàn tất từ thời gian.

## Lưu trữ và giới hạn bảo mật

Named volumes: `studio-db`, `studio-redis`, `studio-storage`, `studio-models`.
Metadata trong DB, media trên disk. UUID và storage path containment, không dùng
filename upload cho shell. Subprocess truyền argument arrays; patch loại bỏ hai
lệnh shell của đường inference. CORS và origin allowlist, local bind, secrets từ
env, app user UID 10001. Container init chỉ sửa ownership của gốc volume.

Không có hệ thống login/multi-tenant. Chỉ dùng localhost hoặc SSH tunnel; nếu
công khai cần reverse proxy có authentication/HTTPS. Không có telemetry ngoài
ứng dụng; Next/HF telemetry bị tắt. Optional TTS là ngoại lệ có công bố và consent.
