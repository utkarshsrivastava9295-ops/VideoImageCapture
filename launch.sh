#!/usr/bin/env bash
# YouTube Frame Capture - Launcher (macOS / Linux)
# Runs backend in background and frontend in foreground. Ctrl+C stops both.

set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"
BACKEND_DIR="$ROOT/backend"
FRONTEND_DIR="$ROOT/frontend"

if [ ! -d "$BACKEND_DIR/.venv" ]; then
  echo "Backend venv not found. Run first: cd backend && python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt"
  exit 1
fi
if [ ! -d "$FRONTEND_DIR/node_modules" ]; then
  echo "Frontend node_modules not found. Run first: cd frontend && npm install"
  exit 1
fi

# Kill backend when this script exits (including Ctrl+C)
BACKEND_PID=""
cleanup() {
  if [ -n "$BACKEND_PID" ]; then
    kill "$BACKEND_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT

echo "Starting Backend (port 8000)..."
(cd "$BACKEND_DIR" && source .venv/bin/activate && uvicorn main:app --reload --port 8000) &
BACKEND_PID=$!

sleep 2

echo "Starting Frontend (port 5173)..."
echo "Backend: http://127.0.0.1:8000"
echo "Frontend: http://localhost:5173"
echo "Press Ctrl+C to stop both."
(cd "$FRONTEND_DIR" && npm run dev)
