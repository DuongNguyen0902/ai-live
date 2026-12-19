#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
printf '\nAI VIDEO STUDIO — diagnostics\n'
for STUDIO_CMD in docker nvidia-smi; do
  if command -v "$STUDIO_CMD" >/dev/null; then printf '%-22s FOUND\n' "$STUDIO_CMD"; else printf '%-22s MISSING\n' "$STUDIO_CMD"; fi
done
source scripts/common.sh
"${COMPOSE[@]}" ps
"${COMPOSE[@]}" exec -T backend python -m scripts.health_report
