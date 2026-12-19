import json
import sys
import urllib.request


def main():
    with urllib.request.urlopen("http://localhost:8000/api/v1/readiness", timeout=10) as response:
        data = json.load(response)
    checks = {
        "Backend API": data["application_ready"],
        "PostgreSQL": data["database"],
        "Redis": data["redis"],
        "GPU Worker": data["worker"],
        "NVIDIA GPU": data["gpu"]["available"],
        "CUDA": data["gpu"]["cuda_available"],
        "Model Checkpoints": data["model"]["ready"],
    }
    print("\nAI VIDEO STUDIO")
    for name, ok in checks.items():
        print(f"{name:20} {'READY' if ok else 'NOT READY'}")
    print("LatentSync           VERSION 1.6")
    if data["cpu_only"]:
        print("CPU DEVELOPMENT MODE — actual GPU inference disabled")
    if data["gpu"].get("model_error"):
        print("Model:", data["gpu"]["model_error"])
    if not data["render_ready"] and not data["cpu_only"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
