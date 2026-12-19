#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "$0")/scripts/common.sh"
# Stop the worker before mutating checkpoints. Existing render is interrupted and remains retryable as a new job.
"${COMPOSE[@]}" stop worker
"${COMPOSE[@]}" run --rm --no-deps worker python -m scripts.bootstrap_models
"${COMPOSE[@]}" up -d worker
