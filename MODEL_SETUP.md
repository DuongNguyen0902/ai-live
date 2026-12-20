# Model và source cố định

| Thành phần | Revision |
|---|---|
| Source ByteDance/LatentSync | `a31d595914a179153e90f4110d5a952cc783bdf2` |
| ByteDance/LatentSync-1.6 | `c42c7e6c8e9c213626389fa7d9a3c444b8536353` |
| stabilityai/sd-vae-ft-mse | `31f26fdeee1355a5c34592e401dd41e45d25a493` |
| Config | `configs/unet/stage2.yaml`, resolution 512 (patch từ config 256 của runtime pinned), cross-attention 384 |

Manifest máy đọc: `engines/latentsync/model_manifest.json`. Revision được xác
minh qua GitHub/Hugging Face; SHA-256 asset lấy từ metadata LFS chính thức,
VAE config được hash từ nội dung ở revision cố định. Có fingerprint cho 63
file source runtime. Source integration đã tải và xác minh; chưa tải toàn bộ
checkpoint nặng trong workspace này.

Runtime được giữ ở revision đã tích hợp, gồm patch an toàn hiện có. Theo
[model card chính thức](https://huggingface.co/ByteDance/LatentSync-1.6), 1.6 dùng
cùng kiến trúc; chuyển phiên bản bằng checkpoint và resolution. Bootstrap đổi
`resolution: 256` thành `resolution: 512` trong `stage2.yaml`, giữ nguyên model
architecture. Hash config trong manifest là hash source gốc; receipt ghi hash
sau patch. Bản cài 1.5 được kiểm tra receipt trước khi nâng config.
Chưa nghiệm thu inference 1.6 trên GPU; CPU chỉ xác minh app/config/source.

## Asset inference

- `latentsync_unet.pt`: khoảng 5,07 GB.
- `whisper/tiny.pt`: khoảng 75,6 MB.
- `auxiliary/2DFAN4-cd938726ad.zip`: khoảng 96,3 MB.
- `auxiliary/s3fd-619a316812.pth`: khoảng 89,8 MB.
- `vae/config.json`, `vae/diffusion_pytorch_model.safetensors`: khoảng 334,6 MB.

Chỉ tải U-Net/Whisper 1.6, VAE và face checkpoints; không tải SyncNet/training-only hoặc video người thật mẫu.
FAN/S3FD tiếp tục dùng asset của repository 1.5 ở revision đã ghim.
Face checkpoint được link vào TORCH_HOME/hub/checkpoints. VAE và tokenizer
được load local; inference chạy với HF_HUB_OFFLINE/TRANSFORMERS_OFFLINE.

Image GPU tải source lúc build; worker tải model lúc boot và kiểm full hash.
HF local cache hỗ trợ tiếp tục tải. Receipt `.verified.json` lưu manifest hash,
size, mtime; readiness kiểm receipt, worker startup rehash tất cả asset. Không
coi checkpoint chỉ tồn tại là đã verified.

Khôi phục:

```bash
bash download_models.sh
bash doctor.sh
```

Script dừng worker trước khi cập nhật model. Không chạy khi cần giữ một render
đang chạy; render bị dừng phải tạo lại. Model volume không mất khi restart.

## Patch bắt buộc, có fail-closed đối chiếu source

0. `configs/unet/stage2.yaml`: resolution 512 cho checkpoint 1.6.
1. `scripts/inference.py`: load VAE từ `STUDIO_VAE_PATH`, `local_files_only=True`.
2. `image_processor.py`: đổi mặc định `allow_multi_faces` từ True sang False.
   Dùng `engines.latentsync.face_detection.single_face_landmarks` để lọc các
   detection SFD confidence <0.9 hoặc cạnh <40px trước khi ước lượng landmark.
   Hai khuôn mặt hợp lệ vẫn bị từ chối. Đây là policy detector, không đổi weights.
3. `utils/util.py` và `pipelines/lipsync_pipeline.py`: thay 2 lệnh FFmpeg shell
   bằng argument arrays, `check=True`.

Không đổi weights, U-Net, scheduler, temporal layers, diffusion hoặc checkpoint
loading. Mỗi job dùng working directory riêng và symlink code/config/model;
folder `temp` cố định của upstream không còn va chạm giữa các job.

Receipt source có `patch_version`. Bootstrap kiểm tra đủ hash cũ trước khi nâng
patch cho bản đã cài; worker từ chối source chưa nâng patch. `PYTHONPATH` của job
bao gồm working directory và app root để load helper mặt từ source ứng dụng.
Bộ lọc đã có regression test CPU với các bounding box ghi được từ lần GPU trước;
vẫn cần xác nhận lại nhận diện từng frame và render trên GPU sau khi thuê máy mới.

Dùng đúng các cờ đã kiểm tra trong parser của source pinned: config, checkpoint,
steps, guidance, seed, video, audio, video_out_path. Không truyền `--temp_dir`
vì revision này không hỗ trợ cờ đó.

Application policy steps 1–50, guidance 1–2.5, seed 0–2^31−1; upstream argparse
không áp giới hạn số tương đương. Đây là giới hạn bảo vệ POC, không phải tuyên
bố mọi tổ hợp đều có chất lượng tốt. Inference gọi tiến trình mới cho mỗi job:
chi phí bao gồm load model, đổi lại cô lập OOM và cleanup rõ ràng.

Dependency compatibility adjustment: upstream MediaPipe 0.10.11 no longer resolved
from the package index used during this session. MediaPipe 0.10.15 CPython 3.10
manylinux wheel was downloaded and its metadata inspected: numpy<2 and
protobuf>=4.25.3,<5. GPU pins use MediaPipe 0.10.15/protobuf 4.25.3 and add
libportaudio2 required by its audio import closure. This is a verified package
availability/metadata check, not a completed GPU runtime test.
