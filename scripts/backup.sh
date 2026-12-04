#!/usr/bin/env bash
# Daily backup: a PostgreSQL dump (custom format) and an archive of the S3 storage volume.
#
#   scripts/backup.sh                 # writes backups/<timestamp>/{db.dump,storage.tar.gz}
#   BACKUP_DIR=/Volumes/Disk/lms BACKUP_KEEP_DAYS=30 scripts/backup.sh
#
# Old backup folders beyond BACKUP_KEEP_DAYS (default 14) are deleted. Run it from cron or
# launchd once a day (see the README). The stack must be running (docker compose up -d).
set -euo pipefail

cd "$(dirname "$0")/.."
BACKUP_DIR="${BACKUP_DIR:-$PWD/backups}"
KEEP_DAYS="${BACKUP_KEEP_DAYS:-14}"
STAMP="$(date +%Y%m%d-%H%M%S)"
TARGET="$BACKUP_DIR/$STAMP"
DB_USER="${POSTGRES_USER:-lms}"
DB_NAME="${POSTGRES_DB:-lms}"

mkdir -p "$TARGET"
chmod 700 "$BACKUP_DIR" "$TARGET"

echo "[backup] database -> $TARGET/db.dump"
docker compose exec -T postgres pg_dump -U "$DB_USER" -d "$DB_NAME" --format=custom --no-owner \
  > "$TARGET/db.dump.partial"
mv "$TARGET/db.dump.partial" "$TARGET/db.dump"

STORAGE_ID="$(docker compose ps -q storage)"
if [[ -n "$STORAGE_ID" ]]; then
  echo "[backup] storage -> $TARGET/storage.tar.gz"
  docker run --rm --volumes-from "$STORAGE_ID" -v "$TARGET:/backup" alpine:3.20 \
    tar czf /backup/storage.tar.gz -C /data .
else
  echo "[backup] storage container is not running; skipping files" >&2
fi

# A quick integrity check: the dump must list its contents.
docker compose exec -T postgres pg_restore --list < "$TARGET/db.dump" > /dev/null
(cd "$TARGET" && shasum -a 256 ./* > SHA256SUMS)
echo "[backup] done: $(du -sh "$TARGET" | cut -f1)"

# Retention: delete backup folders older than KEEP_DAYS.
find "$BACKUP_DIR" -mindepth 1 -maxdepth 1 -type d -name '20*' -mtime "+$KEEP_DAYS" -print \
  -exec rm -rf {} +
