# Benchmark tiếng Việt

Mục tiêu: cùng video/audio, LatentSync 1.6 có tự nhiên hơn MuseTalk 1.5 không,
và đổi bao nhiêu GPU compute/time? Không suy luận chất lượng tiếng Việt từ
một số đo SyncNet hoặc từ tên preset.

## Thiết kế phép thử

Dùng người có quyền thao tác khuôn mặt/giọng nói, ánh sáng đều, mặt chính diện,
chỉ một mặt trong khung hình. Bắt đầu 5–10 giây rồi 30 giây. Cùng source audio,
video và seed 1247; lưu cấu hình MuseTalk ở hệ thống hiện tại. Tắt nhạc nền.
Kịch bản phát âm b/m/p có sẵn ở Studio, ngoài kịch bản giới thiệu sản phẩm.

| Preset | Steps | Guidance |
|---|---:|---:|
| Economy | 20 | 1.5 |
| Balanced | 25 | 1.5 |
| Quality | 30 | 1.5 |
| Lip-Sync Priority | 30 | 2.0 |
| High Quality | 40 | 2.0 |
| Experimental | 50 | 2.5 |

Bắt đầu Quality và Lip-Sync Priority. Đây là cấu hình thử, không phải xếp hạng
đảm bảo chất lượng. Nhiều steps/guidance có thể làm chậm, nhấp nháy hoặc méo.

## Quy trình

Studio chọn video/audio, nghe trước → Benchmark chọn presets → optional import
MuseTalk đã tạo từ chính cặp đầu vào (cần audio và duration khớp) → xác nhận
cùng nguồn → chạy → dùng video kết quả làm playback master → chấm điểm 1–10
riêng từng output và MuseTalk → xuất CSV/JSON. Baseline cùng nguồn hiện do
operator xác nhận, hệ thống không tự chứng minh danh tính nguồn.

## Số đo và hạn chế

- Inference time là wall time subprocess, bao gồm load model/face alignment,
  không gồm preprocessing/export/queue. Total processing time đo riêng.
- Peak VRAM lấy NVML toàn GPU theo mẫu, không phải riêng tensor model;
  có thể bỏ lỡ đỉnh dưới chu kỳ lấy mẫu. Không chạy ứng dụng GPU khác khi benchmark.
- Cost = inference seconds / 3600 × giá USD/giờ đã cấu hình. RTF = inference
  seconds / output duration. Cost/minute = cost / (duration/60).
- Đây là estimated GPU compute; rental billing còn tính idle/startup/download,
  preprocessing và các chi phí khác. Không phải invoice.
- Ước tính trước render chỉ có sau >=3 output cùng GPU, config, input dimensions,
  export preset và thời lượng trong ±25%. Dùng median runtime scale theo duration;
  không phải SLA. So sánh cold-load nhất quán vì mỗi job load model lại.
- SyncNet confidence/distance/offset: **N/A**, runtime/checkpoint chưa được
  xác minh nên không tích hợp chỉ để in ra điểm. Không bịa kết quả.
- Technical validation decode toàn file, có audio/video, FPS/resolution,
  duration tolerance 0,15s và A/V stream duration delta. Timestamp check này
  không đo lệch nội dung âm thanh/môi hay mọi PTS discontinuity.

Chấm 7 tiêu chí: khẩu hình Việt, tự nhiên miệng, môi/răng, khuôn mặt, temporal,
giữ cơ thể/bối cảnh, tổng thể. Trọng số đề xuất 35/20/15/10/10/5/5 cho khẩu
hình, miệng/răng, danh tính, temporal, preservation, cost, speed. Chưa tính
composite do chưa hiệu chuẩn thang cost/speed và không tự biến giá trị thiếu
thành điểm 0. Điểm tổng thể là ý kiến người chấm, không phải composite tự động.

POC chỉ được kết luận tốt hơn khi có output thật, review cùng tiêu chuẩn và
số đo GPU thực. Repo này chưa chứa kết luận thắng/thua hoặc benchmark giả.
