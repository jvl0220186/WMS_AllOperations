#!/bin/sh
set -eu

if [ "${1:-}" = "api" ]; then
  alembic upgrade head
  python -m app.seed
  exec uvicorn app.main:app --host 0.0.0.0 --port 8000
fi

if [ "${1:-}" = "worker" ]; then
  exec celery -A app.workers.celery_app:celery_app worker --loglevel=INFO
fi

if [ "${1:-}" = "scheduler" ]; then
  exec celery -A app.workers.celery_app:celery_app beat --loglevel=INFO
fi

exec "$@"
