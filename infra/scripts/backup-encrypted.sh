#!/bin/sh
# Daily encrypted backup. The passphrase lives in the login Keychain as
# service personal-hq-backup, account backup.
#
# The archive is written locally (encrypted) and copied to iCloud Drive. A
# launchd job can create files in iCloud but macOS denies it rename/delete
# there, so the copy is a plain create and local retention is authoritative.
set -eu
cd "$(dirname "$0")/../.."
umask 077
export PATH="/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"

local="$PWD/backups/encrypted"
dest="${HQ_BACKUP_DEST:-$HOME/Library/Mobile Documents/com~apple~CloudDocs/PersonalHQ-Backups}"
retain="${HQ_BACKUP_RETAIN:-30}"
mkdir -p "$local" "$dest" backups

pass=$(security find-generic-password -w -s personal-hq-backup -a backup 2>/dev/null || true)
if [ -z "$pass" ]; then
  echo "No backup passphrase in the login Keychain." >&2
  exit 1
fi

dir=$(sh infra/scripts/backup.sh)
cp .env "$dir/.env"
notes=$(sed -n 's/^HQ_NOTES_DIR=//p' .env | head -1)
if [ -n "$notes" ] && [ -d "$notes" ]; then
  cp -R "$notes" "$dir/notes"
fi
stamp=$(basename "$dir" | cut -d. -f1)
archive="$local/personal-hq-$stamp.tar.gz.enc"
check=$(mktemp "${TMPDIR:-/tmp}/personal-hq-backup.XXXXXX")

export HQ_BACKUP_PASSPHRASE="$pass"
tar -czf - -C "$dir" . |
  openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt \
    -pass env:HQ_BACKUP_PASSPHRASE -out "$archive"

if HQ_BACKUP_PASSPHRASE="$pass" openssl enc -d -aes-256-cbc -pbkdf2 \
  -iter 200000 -pass env:HQ_BACKUP_PASSPHRASE -in "$archive" \
  -out "$check" 2>/dev/null && tar -tzf "$check" >/dev/null 2>&1; then
  rm -f "$check"
  cp "$archive" "$dest/personal-hq-$stamp.tar.gz.enc"
  rm -rf "$dir"
  printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$archive" \
    >> backups/encrypted.log
  ls -1t "$local"/personal-hq-*.tar.gz.enc 2>/dev/null |
    tail -n +$((retain + 1)) |
    while IFS= read -r old; do rm -f "$old"; done
  # iCloud pruning is best-effort; launchd may be denied delete permission.
  ls -1t "$dest"/personal-hq-*.tar.gz.enc 2>/dev/null |
    tail -n +$((retain + 1)) |
    while IFS= read -r old; do rm -f "$old" 2>/dev/null || true; done
  echo "Encrypted backup written: $archive"
else
  rm -f "$check" "$archive"
  echo "Backup verification failed; staging kept at $dir" >&2
  exit 1
fi
