# API v1

Prefix `/api/v1`. Swagger `/docs`, schema `/openapi.json` trên backend :8000.
Trình duyệt dùng cùng prefix qua Next rewrite ở :3000. UUID cho các ID.
Ứng dụng local không có authentication; origin mặc định http://localhost:3000.

| Method | Endpoint | Mục đích |
|---|---|---|
| GET | /health | API + database liveness |
| GET | /readiness | Database/Redis/worker/GPU/model readiness, render_ready |
| GET | /system/gpu | Hardware telemetry thật và lịch sử lấy mẫu |
| GET | /system/model | Version/revision, trạng thái integrity |
| POST | /assets/video, /assets/audio | multipart `file`, `rights_confirmed=true`; 201 |
| GET | /assets | Danh sách, optional kind=video/audio |
| GET/DELETE | /assets/{id} | Metadata/xóa media chưa được tham chiếu |
| GET | /assets/{id}/content | Media, Range requests; ?download=true |
| GET | /assets/{id}/thumbnail | JPEG thumbnail |
| GET | /tts/voices | Danh sách hai giọng demo/provider hiện tại |
| POST | /tts/generate | text, voice, speed −30..30, network_consent, rights_confirmed; 201 |
| POST | /renders | Xếp job GPU; 202, hoặc 503 khi GPU chưa sẵn sàng |
| GET | /renders | History; status, preset, after ISO date, limit 1–200 |
| GET/DELETE | /renders/{id} | Job/config/cost/output hoặc xóa terminal job |
| POST | /renders/{id}/cancel | Hủy queued hoặc yêu cầu hủy active |
| GET | /renders/{id}/logs | Tail job logs |
| GET | /renders/{id}/content, /download | MP4, ?download=true để attachment |
| GET | /renders/{id}/thumbnail | Output thumbnail |
| GET | /estimates | Ước tính từ >=3 render tương đương cùng GPU |
| GET/POST | /benchmarks | Danh sách/tạo các profile chạy lần lượt |
| GET | /benchmarks/{id}, /results | Job matrix + baseline |
| GET | /benchmarks/{id}/export?format=json hoặc csv | Xuất số đo và reviews |
| POST | /quality/review | Lưu điểm thủ công, 201 |
| GET | /quality/{render_id} | Technical, reviews, weights; không tính tổng thiếu dữ liệu |
| GET/PATCH | /settings | Provider và giá GPU; không trả secrets |

## Render payload

```json
{
  "name": "POC tiếng Việt",
  "video_id": "UUID-video",
  "audio_id": "UUID-audio",
  "preset": "Quality",
  "steps": 30,
  "guidance": 1.5,
  "seed": 1247,
  "hourly_price": 0.5,
  "output_preset": "Original",
  "duration_strategy": "reject",
  "ai_label": false,
  "rights_confirmed": true
}
```

steps/guidance có thể bỏ để dùng preset. Benchmark thêm `presets` (1–6 profile
khác nhau), optional `musetalk_id`, `baseline_confirmed=true` nếu import.

Quality: đúng một trong job_id/benchmark_result_id; scores đủ 7 key, giá trị
1–10: vietnamese_lipsync, mouth_naturalness, teeth_quality, identity,
temporal_consistency, preservation, overall. Notes tối đa 3000 ký tự.

Estimate query gồm video_id, audio_id, steps, guidance, output_preset, hourly_price.
Không có dữ liệu đủ tương đương sẽ trả available=false, giá/time null.

Lỗi nhất quán: `{"error":{"code":"GPU_NOT_READY","message":"..."}}`.
Validation error 422 có field names, không echo nội dung script/secrets.
400/415/413/422 cho input, 404 không thấy media, 409 conflict/in-use/terminal,
503 GPU/queue unavailable, 502 TTS provider thất bại. Upload kiểm cả extension,
container và nội dung decode; không chỉ MIME do client khai báo.

## External TTS contract

Quản trị viên cấu hình EXTERNAL_TTS_URL HTTPS và EXTERNAL_TTS_KEY ở env.
POST `{text,voice,speed}` với Bearer key; response là **audio bytes trực tiếp**,
không URL. Không follow redirects hoặc tải URL media do provider trả.
Giới hạn thời gian/size; chuẩn hóa và kiểm FFmpeg trước khi lưu. Không tự gửi
script/media cho provider nếu request chưa có network_consent.
