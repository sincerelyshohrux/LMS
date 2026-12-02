#!/bin/sh
set -e

# Only the API container migrates; the worker sets RUN_MIGRATIONS=false.
if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
    alembic upgrade head
    # Advisory-locked, so several replicas starting at once is safe.
    python -m app.cli sync-permissions
fi

exec "$@"
