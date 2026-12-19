# Third-party notices and model usage

Bản này không xác nhận toàn bộ quyền thương mại. Không phân phối checkpoint
hoặc video người thật mẫu trong source archive. Operator cần quyền dùng mặt,
giọng nói, source video và đánh giá điều khoản từng thành phần trước phát hành.

| Thành phần | Nguồn / thông tin giấy phép |
|---|---|
| LatentSync source | ByteDance/LatentSync pinned a31d595…; LICENSE đã kiểm: Apache-2.0. Giữ notices khi phân phối source/patch |
| LatentSync 1.6 weights | [Model card](https://huggingface.co/ByteDance/LatentSync-1.6) gắn `openrail++`; không suy ra toàn bộ quyền thương mại của pipeline từ nhãn này |
| Whisper / tiny | [OpenAI Whisper](https://github.com/openai/whisper), MIT theo upstream; implementation vendored trong LatentSync có sửa đổi và attribution riêng |
| VAE | [stabilityai/sd-vae-ft-mse](https://huggingface.co/stabilityai/sd-vae-ft-mse), model card revision được kiểm gắn MIT; xem đầy đủ terms/model card khi sử dụng |
| face-alignment code | [1adrianb/face-alignment](https://github.com/1adrianb/face-alignment), BSD-3-Clause theo project; code license không tự chứng minh quyền với training datasets/weights |
| FAN / S3FD checkpoints | Tải từ auxiliary của LatentSync 1.5, integrity pinned. Chưa hoàn thành review độc lập quyền thương mại/nguồn dữ liệu của các weights này |
| Face restoration/alignment utilities | Upstream ghi adapted from StyleSync; pipelines ghi adapted from AnimateDiff, Whisper audio2feature từ MuseTalk. Giữ original headers; cần review cả dependency provenance trước thương mại |
| MediaPipe | [google-ai-edge/mediapipe](https://github.com/google-ai-edge/mediapipe), Apache-2.0 source; kiểm terms của từng bundled model nếu sử dụng chúng |
| Edge TTS adapter | [rany2/edge-tts](https://github.com/rany2/edge-tts), LGPL-3.0 code theo project; dịch vụ Microsoft bên ngoài có điều khoản riêng, không phải commercial API chính thức được xác minh |
| External TTS | Provider do operator cấu hình; API key và điều khoản của operator; không có quyền thương mại mặc định từ app |
| PyTorch/torchvision | BSD-style upstream licenses và third-party CUDA notices |
| CUDA/cuDNN image | NVIDIA container/toolkit và CUDA/cuDNN licenses; cần review terms NVIDIA |
| FFmpeg | Image distro packages có GPL/LGPL tùy build; libx264 H.264 và AAC có thể có cân nhắc giấy phép/patent theo môi trường phân phối |
| Next.js/React/Tailwind/shadcn patterns/Lucide | MIT/ISC tùy project; Radix, cva, clsx, tailwind-merge theo licenses của package |
| FastAPI/SQLAlchemy/Alembic/Pydantic | MIT theo upstream packages |
| Celery | BSD-3-Clause theo upstream |
| PostgreSQL | PostgreSQL License |
| Redis 7.4 | Redis Source Available License 2.0 hoặc SSPL 1.0; xem terms cho use case của bạn |
| OpenCV | Apache-2.0 cho bản dùng ở project, cùng bundled notices/cascade data |
| num2words | LGPL-2.1 theo project |

Bảng là inventory kỹ thuật, không phải tư vấn pháp lý hoặc clearance report.
Các nhãn của dependency là thông tin project; chưa audit toàn bộ transitive
licenses. `docs/CPU_TEST_ENVIRONMENT.txt` và `frontend/package-lock.json` ghi
versions đã resolve; `docker/requirements.inference.txt` ghi inference pins.

Bootstrap giữ source LICENSE chính thức trong upstream runtime và fail nếu
fingerprint nguồn lệch. Các patch chỉ đổi local model loading, multi-face guard
và FFmpeg invocation; không nhận là tác giả kiến trúc/weights LatentSync.
