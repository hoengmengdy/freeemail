#!/bin/sh
# Nightly PostgreSQL backups with retention. Runs inside the postgres image.
set -e
INTERVAL="${BACKUP_INTERVAL_SECONDS:-86400}"
KEEP_DAYS="${BACKUP_RETENTION_DAYS:-14}"
mkdir -p /backups
while :; do
  STAMP=$(date -u +%Y%m%dT%H%M%SZ)
  FILE="/backups/mailbox_hub_${STAMP}.dump"
  echo "[backup] writing $FILE"
  if pg_dump -h "$PGHOST" -U "$PGUSER" -d "$PGDATABASE" -Fc -f "$FILE.partial"; then
    mv "$FILE.partial" "$FILE"
    find /backups -name 'mailbox_hub_*.dump' -mtime +"$KEEP_DAYS" -delete
    echo "[backup] done"
  else
    rm -f "$FILE.partial"
    echo "[backup] FAILED" >&2
  fi
  sleep "$INTERVAL"
done
