#!/usr/bin/env bash
set -euo pipefail
if [[ "${CPU_ONLY:-true}" == "false" ]]; then
  python -m scripts.bootstrap_models
fi
exec python -m celery -A worker.worker:celery worker --loglevel=INFO --pool=solo --concurrency=1 --queues=gpu --hostname=gpu@%h
