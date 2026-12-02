#!/usr/bin/env bash
set -e

mkdir -p /app/backend/uploads/temp

# Start FastAPI AI Service on 127.0.0.1:8000
cd /app/ai-service
uvicorn app.main:app --host "${AI_HOST:-127.0.0.1}" --port "${AI_PORT:-8000}" &
AI_PID=$!

# Start Express Backend on 0.0.0.0:${PORT:-5000}
cd /app/backend
node src/server.js &
BE_PID=$!

cleanup() {
  kill -TERM "$BE_PID" "$AI_PID" 2>/dev/null || true
  wait "$BE_PID" "$AI_PID" 2>/dev/null || true
}
trap cleanup INT TERM

wait -n "$AI_PID" "$BE_PID"
EXIT_CODE=$?
cleanup
exit "$EXIT_CODE"
