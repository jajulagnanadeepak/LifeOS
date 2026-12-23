#!/usr/bin/env sh
# Restores a LifeOS backup made by scripts/backup.sh. THIS REPLACES the current database and files.
# Usage:  scripts/restore.sh backups/lifeos-db-YYYYmmdd-HHMMSS.dump backups/lifeos-storage-YYYYmmdd-HHMMSS.tar.gz
set -eu
DB_DUMP="$1"
FILES="${2:-}"
COMPOSE="${COMPOSE:-docker compose -f docker-compose.yml -f docker-compose.prod.yml}"
printf 'This replaces the LifeOS database%s. Type RESTORE to continue: ' "${FILES:+ and uploaded files}"
read -r answer
[ "$answer" = "RESTORE" ] || { echo "aborted"; exit 1; }

$COMPOSE stop backend
$COMPOSE exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner' < "$DB_DUMP"
if [ -n "$FILES" ]; then
  $COMPOSE run --rm --no-deps -T --entrypoint sh backend -c 'rm -rf /app/storage/* && tar -C /app/storage -xzf -' < "$FILES"
fi
$COMPOSE start backend   # runs `alembic upgrade head` on start
echo "restore complete"
