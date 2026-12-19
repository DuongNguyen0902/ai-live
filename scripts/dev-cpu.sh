#!/usr/bin/env bash
# Local development without Docker, CUDA, Redis or model downloads.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
export CPU_ONLY=true
export DATABASE_URL="sqlite:///$PWD/studio.db"
export STORAGE_ROOT="$PWD/storage"
export CHECKPOINT_ROOT="$PWD/checkpoints"
export ALLOWED_ORIGIN=http://localhost:3000
export API_INTERNAL_URL=http://127.0.0.1:8000
export NEXT_TELEMETRY_DISABLED=1
mkdir -p logs
.venv/bin/python -m alembic -c backend/alembic.ini upgrade head
.venv/bin/python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 >logs/backend-cpu.log 2>&1 &
api_pid=$!
cleanup() {
  kill "$api_pid" "${web_pid:-}" 2>/dev/null || true
}
trap cleanup EXIT INT TERM
npm --prefix frontend run dev -- --hostname 127.0.0.1 >logs/frontend-cpu.log 2>&1 &
web_pid=$!
echo 'CPU development: http://localhost:3000 — logs/backend-cpu.log, logs/frontend-cpu.log'
while kill -0 "$api_pid" 2>/dev/null && kill -0 "$web_pid" 2>/dev/null; do
  sleep 2
done
echo 'A server stopped; inspect logs/backend-cpu.log and logs/frontend-cpu.log' >&2
exit 1
