#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
env_file="${root}/.env"

if [ ! -f "$env_file" ]; then
  echo "check-env-perms: .env не найден — выполните make env" >&2
  exit 1
fi

mode="$(stat -c '%a' "$env_file")"
if [ "$mode" != "600" ]; then
  echo "check-env-perms: .env имеет права ${mode}, нужны 600 (выполните make env-perms)" >&2
  exit 1
fi

if git -C "$root" ls-files --error-unmatch .env >/dev/null 2>&1; then
  echo "check-env-perms: .env отслеживается git — уберите его из индекса" >&2
  exit 1
fi
