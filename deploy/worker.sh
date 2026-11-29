#!/bin/sh
# worker 启动脚本：迁移 -> 循环抓取 -> 导出静态 JSON
set -eu

interval="${FETCH_INTERVAL_SECONDS:-14400}"
max_entries="${FETCH_MAX_ENTRIES:-20}"
export_days="${EXPORT_DAYS:-7}"
export_limit="${EXPORT_LIMIT:-500}"

echo "[worker] start at $(date -Is), interval=${interval}s"

echo "[worker] alembic upgrade head"
python -m alembic upgrade head

while true; do
  echo "[worker] fetch start $(date -Is)"
  if python -m app.jobs.fetch_news_to_db --max-entries "$max_entries"; then
    echo "[worker] fetch ok"
  else
    echo "[worker] fetch failed, continue" >&2
  fi

  echo "[worker] export start $(date -Is)"
  if python -m app.jobs.export_news_to_json --days "$export_days" --limit "$export_limit"; then
    echo "[worker] export ok"
  else
    echo "[worker] export failed, continue" >&2
  fi

  echo "[worker] sleep ${interval}s"
  sleep "$interval"
done
