#!/usr/bin/env sh
set -eu

if [ "${SPIKEAI_RUN_MIGRATIONS:-0}" = "1" ]; then
  uv run --no-sync alembic upgrade head
fi

if [ "$#" -gt 0 ]; then
  exec "$@"
fi

exec uv run --no-sync uvicorn app.main:app \
  --host "${BACKEND_HOST:-0.0.0.0}" \
  --port "${BACKEND_PORT:-8080}" \
  --workers "${BACKEND_WORKERS:-1}"
