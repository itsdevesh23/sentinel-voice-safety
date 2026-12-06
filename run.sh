#!/usr/bin/env bash
set -euo pipefail

echo "[1/4] Setting up Python virtual environment..."
if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi
.venv/bin/pip install -q -r requirements.txt

echo "[2/4] Building React frontend..."
(cd frontend && [ -d node_modules ] || npm ci --silent)
(cd frontend && npm run build)

echo "[3/4] Running automated test suite..."
.venv/bin/python -m pytest backend/tests -q

echo "[4/4] Starting Sentinel on http://127.0.0.1:8000 ..."
exec .venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
