#!/bin/sh
# Daily backup of PostgreSQL + uploaded media for the Docker stack.
# Cron (as root or the deploy user), e.g. every night at 03:15:
#   15 3 * * * /srv/imtihon/deploy/backup.sh >> /var/log/imtihon-backup.log 2>&1
# Copy the backup directory to ANOTHER machine/storage too (rsync, rclone, S3...).
set -eu

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/imtihon}"
KEEP_DAYS="${KEEP_DAYS:-14}"
STAMP="$(date +%Y%m%d-%H%M%S)"
COMPOSE="docker compose -f $PROJECT_DIR/docker-compose.prod.yml --env-file $PROJECT_DIR/backend/.env"

mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"

echo "[$STAMP] database backup"
$COMPOSE exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom --no-owner' \
    > "$BACKUP_DIR/db-$STAMP.dump"

echo "[$STAMP] media backup"
$COMPOSE exec -T backend tar -czf - -C /app media > "$BACKUP_DIR/media-$STAMP.tar.gz"

# refuse to keep empty dumps silently
[ -s "$BACKUP_DIR/db-$STAMP.dump" ] || { echo "database dump is empty!" >&2; exit 1; }

find "$BACKUP_DIR" -type f -mtime +"$KEEP_DAYS" -delete
echo "[$STAMP] done: $(du -sh "$BACKUP_DIR" | cut -f1) in $BACKUP_DIR"

# Restore (example):
#   docker compose -f docker-compose.prod.yml --env-file backend/.env exec -T db \
#     sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner' < db-YYYYMMDD-HHMMSS.dump
