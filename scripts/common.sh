#!/usr/bin/env bash
set -euo pipefail
STUDIO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$STUDIO_ROOT"
command -v docker >/dev/null || { echo 'Docker is missing. See GPU_SETUP.md.' >&2; exit 1; }
docker compose version >/dev/null || { echo 'Docker Compose v2 is required.' >&2; exit 1; }
COMPOSE=(docker compose -f docker-compose.yml)
if [[ -f .env ]] && grep -Eq '^CPU_ONLY=false$' .env; then
  COMPOSE+=(-f docker-compose.gpu.yml)
fi
