$ErrorActionPreference = "Stop"

Write-Host "[1/4] Checking Python virtual environment..."
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    python -m venv .venv
}
.\.venv\Scripts\pip.exe install -q -r requirements.txt

Write-Host "[2/4] Building React frontend..."
Push-Location frontend
if (-not (Test-Path "node_modules")) {
    npm ci --silent
}
npm run build
Pop-Location

Write-Host "[3/4] Running automated test suite..."
.\.venv\Scripts\python.exe -m pytest backend/tests -q

Write-Host "[4/4] Starting Sentinel on http://127.0.0.1:8000 (Ctrl+C to stop)..."
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
