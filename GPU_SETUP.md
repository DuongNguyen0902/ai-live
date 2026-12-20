# Chuẩn bị host GPU

Cấu hình tham chiếu: Ubuntu 22.04, RTX 3090 24 GB, CPU 8 vCPU, RAM 32 GB, SSD
100 GB. Chưa benchmark hay xác minh GPU nào trong workspace phát triển này.
[Upstream](https://github.com/bytedance/LatentSync#-inference) công bố tối thiểu
18 GB VRAM cho LatentSync 1.6. Chưa xác minh mọi profile hoặc clip dài.

Host cần:

1. NVIDIA driver làm `nvidia-smi` hoạt động, hỗ trợ runtime CUDA 12.1.
2. Docker Engine và Docker Compose v2.
3. NVIDIA Container Toolkit đã cấu hình cho Docker.
4. Quyền chạy Docker, Internet để tải source/images/checkpoints lần đầu.

Tài liệu chính thức:

- [Docker Engine trên Ubuntu](https://docs.docker.com/engine/install/ubuntu/)
- [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)
- [CUDA compatibility](https://docs.nvidia.com/deploy/cuda-compatibility/)

Sau khi quản trị viên hoàn thành các bước host:

```bash
nvidia-smi
docker compose version
docker run --rm --gpus device=0 nvidia/cuda:12.1.1-base-ubuntu22.04 nvidia-smi
bash setup.sh
```

Installer chỉ kiểm tra, không tự dùng sudo cài driver, sửa daemon hoặc thay đổi
host. Image GPU có Python 3.10, PyTorch 2.4.1/cu121, torchvision 0.19.1,
FFmpeg và dependency inference; không cần CUDA toolkit trên host ngoài driver.

## Nghiệm thu thật

```bash
bash smoke_test.sh /path/to/authorized-face-video.mp4 /path/to/speech.wav
```

Khi thành công phải có job COMPLETED, MP4 decode được, đủ audio, inference
seconds > 0, peak VRAM > 0, cost được tính. Thấy giao diện hoặc `SYSTEM READY`
chưa thay thế cho nghiệm thu inference.

Các test 5s/30s/sequential đầy đủ trong `tests/gpu/README.md`. Không tự kích hoạt
OOM thật để tránh gây gián đoạn server.

## Truy cập máy chủ từ xa

```bash
ssh -L 3000:127.0.0.1:3000 -L 8000:127.0.0.1:8000 user@gpu-server
```

Mở http://localhost:3000 ở máy cá nhân; Swagger tại http://localhost:8000/docs.
Giữ localhost ở trình duyệt để khớp origin mặc định. Nếu đổi cổng dùng các
biến FRONTEND_PORT/BACKEND_PORT trong `.env`. Ứng dụng chưa có login; không
bind public 0.0.0.0 ở host hoặc mở cổng Internet trực tiếp.

Với Vast.ai, lấy lại host/port từ nút Connect mỗi lần thuê máy mới. Trên Terminal
máy cá nhân có thể dùng helper tự kết nối lại (thay các giá trị mẫu):

```bash
bash scripts/connect-gpu.sh root@SERVER_IP SSH_PORT ~/.ssh/YOUR_KEY
```

Giữ cửa sổ Terminal này mở; Ctrl+C dừng vòng reconnect. Dừng bản CPU local trước
nếu đang chiếm cổng 3000/8000. Khi destroy máy GPU, dừng helper; không tái dùng
địa chỉ cũ. Helper chỉ tạo SSH tunnel, không khởi động lại dịch vụ trên server.
