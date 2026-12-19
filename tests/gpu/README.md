# Real GPU acceptance

No sample human face or voice is redistributed. Set `STUDIO_GPU_VIDEO` and
`STUDIO_GPU_AUDIO` to local authorized inputs (at least 30 seconds each), then:

```bash
STUDIO_API_BASE=http://localhost:8000/api/v1 python -m pytest tests/gpu -m gpu -v
```

The backend must run in GPU mode. These tests call the real API and worker,
verify the pinned model/CUDA state, render 5s and 30s clips, decode downloaded
outputs, verify full speech duration, measure VRAM and costs, and submit two
jobs to verify sequential execution. The application must not contain any test
inference substitutes. OOM recovery is covered at the CPU inference boundary;
real deliberate OOM is not triggered automatically because it can disrupt the
host. Record any naturally occurring OOM and verify the next short job succeeds.
