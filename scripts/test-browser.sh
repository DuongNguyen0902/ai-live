#!/usr/bin/env bash
# Starts isolated CPU API/database/storage and runs browser tests against real services.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
STUDIO_TEST_DIR="$(mktemp -d)"
STUDIO_TEST_PYTHON="${STUDIO_PYTHON:-python3}"
export DATABASE_URL="sqlite:///$STUDIO_TEST_DIR/studio.db" STORAGE_ROOT="$STUDIO_TEST_DIR/storage" CPU_ONLY=true
export ALLOWED_ORIGIN=http://127.0.0.1:3000 STUDIO_URL=http://127.0.0.1:3000 NEXT_TELEMETRY_DISABLED=1
"$STUDIO_TEST_PYTHON" -m alembic -c backend/alembic.ini upgrade head
"$STUDIO_TEST_PYTHON" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 >"$STUDIO_TEST_DIR/api.log" 2>&1 &
STUDIO_API_PID=$!
npm --prefix frontend start >"$STUDIO_TEST_DIR/frontend.log" 2>&1 &
STUDIO_FRONTEND_PID=$!
cleanup() {
  kill "$STUDIO_API_PID" "$STUDIO_FRONTEND_PID" 2>/dev/null || true
  cp "$STUDIO_TEST_DIR/api.log" logs/e2e-api.log
  cp "$STUDIO_TEST_DIR/frontend.log" logs/e2e-frontend.log
  rm -rf -- "$STUDIO_TEST_DIR"
}
trap cleanup EXIT
"$STUDIO_TEST_PYTHON" - <<'PY'
import time,urllib.request
for _ in range(120):
    try:
        urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health',timeout=2)
        urllib.request.urlopen('http://127.0.0.1:3000',timeout=2)
        break
    except Exception:
        time.sleep(.5)
else:
    raise SystemExit('Browser test services did not become ready')
PY
if [[ -n "${STUDIO_INSPECT_SCRIPT:-}" ]]; then node "$STUDIO_INSPECT_SCRIPT"; fi
npm --prefix frontend run test:e2e
