#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "$0")/common.sh"
printf 'Waiting for application and model bootstrap. First download is several GB.\n'
# Each wait is bounded; the worker downloads/resumes assets in its log.
STUDIO_READY=0
for ((STUDIO_ATTEMPT=0; STUDIO_ATTEMPT<720; STUDIO_ATTEMPT++)); do
  if "${COMPOSE[@]}" exec -T backend python -m scripts.health_report > /tmp/studio-health-report.txt 2>/dev/null; then
    if "${COMPOSE[@]}" exec -T frontend node -e "fetch('http://127.0.0.1:3000/').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))" 2>/dev/null; then cat /tmp/studio-health-report.txt; STUDIO_READY=1; break; fi
  fi
  sleep 5
done
[[ "$STUDIO_READY" == '1' ]] || { echo 'Startup incomplete. Run bash doctor.sh and docker compose logs worker.'; exit 1; }
STUDIO_PORT="$(sed -n 's/^FRONTEND_PORT=//p' .env)"
printf '\nFrontend             READY\nApplication URL: http://localhost:%s\n' "${STUDIO_PORT:-3000}"
if grep -q '^CPU_ONLY=true$' .env; then printf 'APPLICATION READY — GPU ACCEPTANCE PENDING\n'; else printf 'SYSTEM READY — run smoke_test.sh with your authorized media\n'; fi
