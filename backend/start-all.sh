#!/bin/sh
# One container for small hostings (Render free plan): database migrations, then the worker in the
# background and the API in the foreground. If either process stops, the container stops, so the host restarts it.
set -e
alembic upgrade head
python -m app.worker &
WORKER=$!
uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" &
API=$!
trap 'kill $WORKER $API 2>/dev/null' TERM INT
# Wait until one of the two stops, then stop the other one too.
while kill -0 $WORKER 2>/dev/null && kill -0 $API 2>/dev/null; do sleep 5; done
kill $WORKER $API 2>/dev/null || true
wait
exit 1
