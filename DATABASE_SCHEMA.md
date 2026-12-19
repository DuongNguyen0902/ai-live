# Database schema

Triển khai: PostgreSQL + SQLAlchemy 2 + Alembic. CPU development mặc định dùng
SQLite; cùng models và migration. Migration initial tạo schema rõ ràng, hỗ trợ
upgrade/downgrade; runtime không tự create_all thay migration.

| Table | Dữ liệu và liên kết |
|---|---|
| media_assets | UUID, loại, tên an toàn, path tương đối, metadata JSON, size, quyền sử dụng, thumbnail |
| scripts | Kịch bản gốc/chuẩn hóa, voice, provider |
| audio_assets | Liên kết media và script tùy chọn |
| render_configs | Preset, steps, guidance, seed, giá GPU, output, chiến lược thời lượng, nhãn AI |
| render_jobs | Video/audio/config FK, benchmark FK tùy chọn, state, cancel, timestamps, heartbeat, log, inference seconds, peak VRAM |
| render_outputs | Job unique FK, path, thumbnail, metadata, technical validation |
| gpu_snapshots | Telemetry JSON, job FK tùy chọn |
| benchmark_runs | Cặp video/audio, MuseTalk FK tùy chọn, xác nhận cùng nguồn |
| benchmark_results | Run FK, job FK tùy chọn, engine, measured metrics JSON |
| quality_reviews | Job hoặc baseline result FK, 7 điểm thủ công, ghi chú |
| model_registry | Model unique, version, manifest |
| app_settings | Key/value JSON cho cài đặt operator và heartbeat worker |

UUID ở mọi bảng thực thể; app_settings dùng natural primary key vì là bảng key/value.
UTC timestamps ở mọi thực thể, DateTime timezone trên PostgreSQL. Index cho
created_at, job state/video/benchmark, queue composite, FK dùng trong lookup.
DB không lưu nhị phân video. Giá GPU snapshot theo từng render_config.

CAS trên state cũ bảo vệ chuyển trạng thái; claim queued cũng CAS.
Create config/job cùng transaction; nếu publish broker lỗi, queued job được
đánh dấu FAILED. Worker startup redeliver queued để khôi phục cửa sổ commit→publish.
Đây là POC single operator, không có transactional outbox đầy đủ.

Asset đang được render/benchmark tham chiếu không thể xóa. Xóa render terminal
xóa output/reviews/telemetry liên quan; baseline benchmark giữ lại để đối chứng.
Ghi chú: diagnostics log được giữ trên disk để debug và cần dọn theo chính sách
vận hành, không chứa API key trong đường inference.

```bash
python -m alembic -c backend/alembic.ini upgrade head
python -m alembic -c backend/alembic.ini current
```

Không chạy downgrade trên dữ liệu cần giữ. Backup cả PostgreSQL và media volume;
backup database đơn lẻ không chứa video/checkpoints.
