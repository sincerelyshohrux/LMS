#!/usr/bin/env bash
# Restore a backup made by scripts/backup.sh. THIS REPLACES THE CURRENT DATA.
#
#   scripts/restore.sh backups/20261204-030000            # database and files
#   scripts/restore.sh backups/20261204-030000 --db-only  # database only
set -euo pipefail

cd "$(dirname "$0")/.."
SOURCE="${1:-}"
MODE="${2:-}"
DB_USER="${POSTGRES_USER:-lms}"
DB_NAME="${POSTGRES_DB:-lms}"

if [[ -z "$SOURCE" || ! -f "$SOURCE/db.dump" ]]; then
  echo "usage: scripts/restore.sh <backup folder> [--db-only]" >&2
  exit 1
fi
(cd "$SOURCE" && shasum -a 256 -c SHA256SUMS)

read -r -p "This replaces the database$([[ "$MODE" == "--db-only" ]] || echo " and stored files") with $SOURCE. Type 'restore' to continue: " answer
[[ "$answer" == "restore" ]] || { echo "cancelled"; exit 1; }

echo "[restore] stopping the app"
docker compose stop api worker transcoder frontend

echo "[restore] database"
docker compose exec -T postgres psql -U "$DB_USER" -d postgres -v ON_ERROR_STOP=1 \
  -c "DROP DATABASE IF EXISTS \"$DB_NAME\" WITH (FORCE);" \
  -c "CREATE DATABASE \"$DB_NAME\" OWNER \"$DB_USER\";"
docker compose exec -T postgres pg_restore -U "$DB_USER" -d "$DB_NAME" --no-owner --exit-on-error \
  < "$SOURCE/db.dump"

if [[ "$MODE" != "--db-only" && -f "$SOURCE/storage.tar.gz" ]]; then
  echo "[restore] stored files"
  docker compose stop storage
  STORAGE_ID="$(docker compose ps -aq storage)"
  docker run --rm --volumes-from "$STORAGE_ID" -v "$(cd "$SOURCE" && pwd):/backup:ro" alpine:3.20 \
    sh -c 'find /data -mindepth 1 -delete && tar xzf /backup/storage.tar.gz -C /data'
  docker compose start storage
fi

echo "[restore] starting the app"
docker compose up -d
echo "[restore] done. If the code is newer than the backup, run: docker compose exec api alembic upgrade head"
