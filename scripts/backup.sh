#!/usr/bin/env sh
# Backs up the LifeOS PostgreSQL database and uploaded files from the Docker Compose stack.
# Usage (from the repo root):  scripts/backup.sh [backup-dir]     default: ./backups
# Schedule it with cron, e.g.:  15 3 * * *  cd /opt/lifeos && scripts/backup.sh >> backups/backup.log 2>&1
# Copy the results off the server: a backup on the same disk is not a backup.
set -eu
DIR="${1:-./backups}"
STAMP="$(date +%Y%m%d-%H%M%S)"
KEEP_DAYS="${KEEP_DAYS:-14}"
COMPOSE="${COMPOSE:-docker compose -f docker-compose.yml -f docker-compose.prod.yml}"
mkdir -p "$DIR"
umask 077  # backups contain personal data

# Database: custom-format dump (restore with pg_restore).
$COMPOSE exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$DIR/lifeos-db-$STAMP.dump"
# Uploaded documents (the storage volume mounted at /app/storage in the backend).
$COMPOSE exec -T backend tar -C /app/storage -czf - . > "$DIR/lifeos-storage-$STAMP.tar.gz"

[ -s "$DIR/lifeos-db-$STAMP.dump" ] || { echo "database dump is empty" >&2; exit 1; }
find "$DIR" -name 'lifeos-*' -type f -mtime +"$KEEP_DAYS" -delete
echo "backup ok: $DIR/lifeos-db-$STAMP.dump $DIR/lifeos-storage-$STAMP.tar.gz"
