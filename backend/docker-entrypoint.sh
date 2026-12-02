#!/bin/sh
set -e

# Only the API container migrates; the worker sets RUN_MIGRATIONS=false.
if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
    alembic upgrade head
    # Advisory-locked, so several replicas starting at once is safe.
    python -m app.cli sync-permissions
    # Idempotent: creates the media bucket and (re)applies its CORS rules.
    if [ "${INIT_STORAGE:-true}" = "true" ]; then
        python -m app.cli init-storage
    fi
fi

exec "$@"
