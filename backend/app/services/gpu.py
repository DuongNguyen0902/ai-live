import time


def telemetry(check_torch=False):
    data = {
        "available": False,
        "name": None,
        "driver": None,
        "total_mb": None,
        "used_mb": None,
        "free_mb": None,
        "utilization": None,
        "temperature": None,
        "cuda_available": False,
        "cuda_runtime": None,
        "torch_version": None,
        "error": "GPU NOT CONNECTED",
    }
    try:
        import pynvml as nv

        nv.nvmlInit()
        try:
            handle = nv.nvmlDeviceGetHandleByIndex(0)
            memory = nv.nvmlDeviceGetMemoryInfo(handle)
            data.update(
                available=True,
                name=nv.nvmlDeviceGetName(handle),
                driver=nv.nvmlSystemGetDriverVersion(),
                total_mb=memory.total / 1024**2,
                used_mb=memory.used / 1024**2,
                free_mb=memory.free / 1024**2,
                error=None,
            )
            try:
                data.update(
                    utilization=nv.nvmlDeviceGetUtilizationRates(handle).gpu,
                    temperature=nv.nvmlDeviceGetTemperature(handle, nv.NVML_TEMPERATURE_GPU),
                )
            except nv.NVMLError:
                pass
        finally:
            nv.nvmlShutdown()
    except Exception:
        pass
    if check_torch:
        try:
            import torch

            data.update(
                cuda_available=torch.cuda.is_available(),
                cuda_runtime=torch.version.cuda,
                torch_version=torch.__version__,
            )
            if data["cuda_available"]:
                # An allocation/kernel checks driver-runtime compatibility rather than just device enumeration.
                value = torch.ones(1, device="cuda") * 2
                torch.cuda.synchronize()
                del value
            else:
                data["error"] = "PyTorch CUDA unavailable"
        except Exception:
            data.update(cuda_available=False, error="CUDA allocation failed; run doctor.sh on GPU host")
    for key in ("name", "driver"):
        if isinstance(data[key], bytes):
            data[key] = data[key].decode()
    data["timestamp"] = time.time()
    return data
