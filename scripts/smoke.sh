#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

if [ -f .env ]; then
  set -a
  . ./.env
  set +a
fi

backend_port="${SANTA_BACKEND_PORT:-8300}"
frontend_port="${SANTA_FRONTEND_PORT:-3300}"
api="http://localhost:${backend_port}/api/v1"

docker compose down -v --remove-orphans >/dev/null 2>&1 || true
make up

ready_code="000"
for _ in $(seq 1 60); do
  ready_code="$(curl -s -o /dev/null -w '%{http_code}' "http://localhost:${backend_port}/ready" || true)"
  if [ "$ready_code" = "200" ]; then
    break
  fi
  sleep 2
done
if [ "$ready_code" != "200" ]; then
  echo "backend /ready вернул ${ready_code} вместо 200"
  docker compose ps
  exit 1
fi

frontend_code="000"
for _ in $(seq 1 60); do
  frontend_code="$(curl -s -o /dev/null -w '%{http_code}' "http://localhost:${frontend_port}/" || true)"
  if [ "$frontend_code" = "200" ]; then
    break
  fi
  sleep 2
done
if [ "$frontend_code" != "200" ]; then
  echo "frontend http://localhost:${frontend_port}/ вернул ${frontend_code} вместо 200"
  docker compose ps
  exit 1
fi

curl -fsS "${api}/stats" | python3 -c '
import json
import sys

stats = json.load(sys.stdin)
if stats["gifts_count"] <= 0 or stats["collected_minor"] <= 0 or stats["donors_count"] <= 0:
    raise SystemExit("сид-данные не загружены: " + json.dumps(stats, ensure_ascii=False))
if stats["phase"] != "active":
    raise SystemExit("стек не в активной фазе: " + stats["phase"])
print(
    "stats: collected_minor=%s gifts=%s donors=%s level=%s"
    % (stats["collected_minor"], stats["gifts_count"], stats["donors_count"], stats["atmosphere"]["level"])
)
'

echo "smoke ok: backend http://localhost:${backend_port} (ready 200), frontend http://localhost:${frontend_port} (200)"
