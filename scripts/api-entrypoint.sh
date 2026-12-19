#!/usr/bin/env bash
set -euo pipefail
python -m alembic -c backend/alembic.ini upgrade head
exec python -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --workers 1
