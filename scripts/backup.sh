#!/usr/bin/env bash
# Daily backup: a PostgreSQL dump (custom format) and an archive of the S3 storage volume.
#
#   scripts/backup.sh                 # writes backups/<timestamp>/{db.dump,storage.tar.gz}
#   BACKUP_DIR=/Volumes/Disk/lms BACKUP_KEEP_DAYS=30 scripts/backup.sh
#
# Old backup folders beyond BACKUP_KEEP_DAYS (default 14) are deleted. Run it from cron or
# launchd once a day (see the README). The stack must be running (docker compose up -d).
#
# Offsite copies (optional; both may be set). The backup is packed into one archive encrypted
# with AES-256 (passphrase read from BACKUP_PASSPHRASE_FILE, never from the command line) and
# copied off this machine. Without a passphrase file nothing leaves the machine.
#   BACKUP_PASSPHRASE_FILE=~/.lms-backup-pass   # chmod 600; keep a copy somewhere safe
#   OFFSITE_DIR=/Volumes/External/lms           # an external disk or a mounted network share
#   OFFSITE_KEEP_DAYS=60                        # retention there (default 60)
#   OFFSITE_S3_URI=s3://bucket/lms              # any S3-compatible bucket (AWS, Backblaze B2, R2...)
#   OFFSITE_S3_ENDPOINT=https://s3.example.com  # omit for AWS
#   AWS_ACCESS_KEY_ID=... AWS_SECRET_ACCESS_KEY=... AWS_DEFAULT_REGION=...  # from the environment
# Retention in the bucket is a lifecycle rule on the bucket (see the README).
# scripts/backup-decrypt.sh turns an archive back into a folder for scripts/restore.sh.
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

# --- Offsite copies -------------------------------------------------------------------------
if [[ -z "${OFFSITE_DIR:-}" && -z "${OFFSITE_S3_URI:-}" ]]; then
  exit 0
fi
PASS_FILE="${BACKUP_PASSPHRASE_FILE:-}"
if [[ -z "$PASS_FILE" || ! -s "$PASS_FILE" ]]; then
  echo "[offsite] BACKUP_PASSPHRASE_FILE is not set or empty: refusing to copy unencrypted data" >&2
  exit 1
fi
if [[ "$(stat -f %Lp "$PASS_FILE" 2>/dev/null || stat -c %a "$PASS_FILE")" != "600" ]]; then
  echo "[offsite] $PASS_FILE must be readable only by you (chmod 600)" >&2
  exit 1
fi

ARCHIVE="$BACKUP_DIR/$STAMP.tar.enc"
echo "[offsite] encrypting -> $ARCHIVE"
tar -C "$BACKUP_DIR" -cf - "$STAMP" \
  | openssl enc -aes-256-cbc -pbkdf2 -iter 600000 -salt -pass "file:$PASS_FILE" -out "$ARCHIVE.partial"
mv "$ARCHIVE.partial" "$ARCHIVE"
chmod 600 "$ARCHIVE"
(cd "$BACKUP_DIR" && shasum -a 256 "$STAMP.tar.enc" > "$STAMP.tar.enc.sha256")
trap 'rm -f "$ARCHIVE" "$ARCHIVE.sha256"' EXIT

if [[ -n "${OFFSITE_DIR:-}" ]]; then
  if [[ ! -d "$OFFSITE_DIR" ]]; then
    echo "[offsite] $OFFSITE_DIR is not available (disk not mounted?)" >&2
    exit 1
  fi
  echo "[offsite] copying to $OFFSITE_DIR"
  cp "$ARCHIVE" "$OFFSITE_DIR/$STAMP.tar.enc.partial"
  mv "$OFFSITE_DIR/$STAMP.tar.enc.partial" "$OFFSITE_DIR/$STAMP.tar.enc"
  cp "$ARCHIVE.sha256" "$OFFSITE_DIR/"
  (cd "$OFFSITE_DIR" && shasum -a 256 -c "$STAMP.tar.enc.sha256" > /dev/null)
  find "$OFFSITE_DIR" -maxdepth 1 -type f -name '20*.tar.enc*' -mtime "+${OFFSITE_KEEP_DAYS:-60}" \
    -print -delete
fi

if [[ -n "${OFFSITE_S3_URI:-}" ]]; then
  echo "[offsite] uploading to $OFFSITE_S3_URI"
  # Credentials pass through by name only (-e VAR), so they never appear in process lists.
  aws=(docker run --rm -e AWS_ACCESS_KEY_ID -e AWS_SECRET_ACCESS_KEY -e AWS_SESSION_TOKEN
    -e AWS_DEFAULT_REGION -v "$BACKUP_DIR:/backup:ro" amazon/aws-cli:2.22.35)
  endpoint=()
  [[ -n "${OFFSITE_S3_ENDPOINT:-}" ]] && endpoint=(--endpoint-url "$OFFSITE_S3_ENDPOINT")
  for f in "$STAMP.tar.enc" "$STAMP.tar.enc.sha256"; do
    "${aws[@]}" ${endpoint[@]+"${endpoint[@]}"} s3 cp --only-show-errors "/backup/$f" "${OFFSITE_S3_URI%/}/$f"
  done
fi
echo "[offsite] done"
