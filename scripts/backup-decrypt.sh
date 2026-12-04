#!/usr/bin/env bash
# Turn an offsite archive made by scripts/backup.sh back into a backup folder.
#
#   BACKUP_PASSPHRASE_FILE=~/.lms-backup-pass scripts/backup-decrypt.sh 20261204-030000.tar.enc [dest]
#   scripts/restore.sh <dest>/20261204-030000
#
# dest defaults to ./backups. The archive's .sha256 file is checked when it sits next to it.
set -euo pipefail

ARCHIVE="${1:-}"
DEST="${2:-$(cd "$(dirname "$0")/.." && pwd)/backups}"
PASS_FILE="${BACKUP_PASSPHRASE_FILE:-}"
if [[ -z "$ARCHIVE" || ! -f "$ARCHIVE" ]]; then
  echo "usage: BACKUP_PASSPHRASE_FILE=<file> scripts/backup-decrypt.sh <archive.tar.enc> [dest]" >&2
  exit 1
fi
if [[ -z "$PASS_FILE" || ! -s "$PASS_FILE" ]]; then
  echo "set BACKUP_PASSPHRASE_FILE to the file holding the backup passphrase" >&2
  exit 1
fi
if [[ -f "$ARCHIVE.sha256" ]]; then
  (cd "$(dirname "$ARCHIVE")" && shasum -a 256 -c "$(basename "$ARCHIVE").sha256")
fi
mkdir -p "$DEST"
chmod 700 "$DEST"
openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000 -pass "file:$PASS_FILE" -in "$ARCHIVE" \
  | tar -C "$DEST" -xf - \
  || { echo "could not decrypt: wrong passphrase or a damaged archive" >&2; exit 1; }
NAME="$(basename "$ARCHIVE" .tar.enc)"
(cd "$DEST/$NAME" && shasum -a 256 -c SHA256SUMS > /dev/null)
echo "decrypted to $DEST/$NAME (checksums OK). Restore with: scripts/restore.sh $DEST/$NAME"
