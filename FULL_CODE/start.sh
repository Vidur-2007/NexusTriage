#!/usr/bin/env sh
# Nexus Triage without Docker (macOS / Linux / Git Bash). Run from FULL_CODE/: ./start.sh
# Starts the API on :8000 and, if web/ exists, the web app on :5173. Ctrl+C stops both.
set -e
cd "$(dirname "$0")"
if [ -x backend/.venv/bin/python ]; then PY=backend/.venv/bin/python
elif [ -x backend/.venv/Scripts/python.exe ]; then PY=backend/.venv/Scripts/python.exe
else echo "No backend/.venv: follow README 'Setup' first." >&2; exit 1; fi
[ -f data/intake_train.csv ] || echo "warning: data pack not in FULL_CODE/data/ (demo cases, replay and simulation need it)" >&2
(cd backend && "../$PY" -m nexus serve --host 127.0.0.1 --port 8000) &
API_PID=$!
trap 'kill $API_PID 2>/dev/null' EXIT INT TERM
echo "API: http://127.0.0.1:8000/api  (docs: http://127.0.0.1:8000/docs)"
if [ -f web/package.json ]; then
  cd web
  [ -d node_modules ] || npm ci
  VITE_API_URL=http://localhost:8000 VITE_USE_MOCKS=false npm run dev -- --port 5173
else
  echo "web/ not built yet: API only."
  wait $API_PID
fi
