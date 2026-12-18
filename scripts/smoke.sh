#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

make env-perms >/dev/null

set -a
. ./.env
set +a

if [ "${1:-}" = "prod" ] || [ "${SMOKE_PROD:-0}" = "1" ]; then
  base="${SMOKE_PROD_URL:-${NEXT_PUBLIC_SITE_URL:-}}"
  if [ -z "$base" ]; then
    echo "smoke prod: задайте SMOKE_PROD_URL или NEXT_PUBLIC_SITE_URL"
    exit 1
  fi
  base="${base%/}"
  curl_opts=(-sS)
  if [ "${SMOKE_INSECURE:-0}" = "1" ]; then
    curl_opts+=(-k)
  fi
  for path in /docs /redoc /openapi.json; do
    code="$(curl "${curl_opts[@]}" -o /dev/null -w '%{http_code}' "${base}${path}" || true)"
    if [ "$code" != "404" ]; then
      echo "smoke prod: ${base}${path} вернул ${code} вместо 404"
      exit 1
    fi
  done
  headers="$(curl "${curl_opts[@]}" -D - -o /dev/null "${base}/" || true)"
  if ! printf '%s\n' "$headers" | grep -qi '^strict-transport-security:'; then
    echo "smoke prod: нет Strict-Transport-Security на ${base}/"
    exit 1
  fi
  if ! printf '%s\n' "$headers" | grep -qi '^content-security-policy:'; then
    echo "smoke prod: нет Content-Security-Policy на ${base}/"
    exit 1
  fi
  echo "smoke prod ok: ${base} — /docs, /redoc, /openapi.json отвечают 404, заголовки безопасности на месте"
  exit 0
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
