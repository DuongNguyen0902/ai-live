#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "$0")/scripts/common.sh"
[[ -f .env ]] || { echo 'Run bash setup.sh first.'; exit 1; }
"${COMPOSE[@]}" up -d
bash scripts/wait-ready.sh
