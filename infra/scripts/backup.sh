#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
umask 077
root=${1:-backups}
mkdir -p "$root"
dir=$(mktemp -d "$root/$(date -u +%Y%m%dT%H%M%SZ).XXXXXX")
for db in personal_hq n8n; do
  docker compose --env-file "${HQ_ENV_FILE:-.env}" -f infra/docker-compose.yml exec -T db pg_dump -U postgres -Fc "$db" > "$dir/$db.partial"
  mv "$dir/$db.partial" "$dir/$db.dump"
done
printf '%s\n' "$dir"
