#!/bin/sh
# 每日数据库备份：pg_dump 自定义格式，保留 N 天
# 用法：crontab -e 加入
#   30 3 * * * /srv/ai-rss/app/deploy/backup.sh >> /srv/ai-rss/backups/backup.log 2>&1
set -eu

COMPOSE_DIR="${AI_RSS_COMPOSE_DIR:-/srv/ai-rss/app/deploy}"
BACKUP_DIR="${AI_RSS_BACKUP_DIR:-/srv/ai-rss/backups}"
KEEP_DAYS="${BACKUP_KEEP_DAYS:-7}"

mkdir -p "$BACKUP_DIR"
stamp="$(date +%Y%m%d-%H%M%S)"
out="$BACKUP_DIR/ai-rss-$stamp.dump"

docker compose -f "$COMPOSE_DIR/docker-compose.yml" --env-file "$COMPOSE_DIR/.env" \
  exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$out"

echo "[backup] wrote $out ($(du -h "$out" | cut -f1))"

find "$BACKUP_DIR" -name 'ai-rss-*.dump' -mtime +"$KEEP_DAYS" -delete
