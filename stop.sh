#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "$0")/scripts/common.sh"
"${COMPOSE[@]}" stop
printf 'Stopped. Database, model assets and videos remain in persistent volumes.\n'
