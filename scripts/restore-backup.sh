#!/bin/sh
# Restore a backup into the running database. DESTRUCTIVE: replaces current data.
#   ./scripts/restore-backup.sh mailbox_hub_20261203T020000Z.dump
set -e
FILE="${1:?usage: restore-backup.sh <backup-file-name>}"
. ./.env
docker compose stop backend worker beat
docker compose run --rm -e PGPASSWORD="$POSTGRES_PASSWORD" --entrypoint "" backup \
  pg_restore -h postgres -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists "/backups/$FILE"
docker compose start backend worker beat
