#!/bin/sh
# Exercise only a newly created, disposable Compose project.
set -eu
cd "$(dirname "$0")/../.."
tmp=$(mktemp -d)
project="hqtest$(openssl rand -hex 8)"
dc() { docker compose --env-file "$tmp/env" -f infra/docker-compose.yml -p "$project" "$@"; }
sql() { dc exec -T db psql -XAt -v ON_ERROR_STOP=1 -U "$1" -d "$2" -c "$3"; }
deny() { if sql "$@" 2>"$tmp/error"; then exit 1; fi; grep -q 'permission denied' "$tmp/error"; }
sh infra/scripts/init-env.sh "$tmp/env"
trap 'dc down -v; rm -f "$tmp/env" "$tmp/error"' EXIT
dc up -d --wait --wait-timeout 120 db || { dc logs --tail 40 db | sed -E "s/[a-f0-9]{64}/REDACTED/g"; exit 1; }
dc build migrate
dc run --rm --no-deps migrate alembic upgrade head
dc run --rm --no-deps migrate alembic downgrade base
dc run --rm --no-deps migrate alembic upgrade head
dc run --rm --no-deps migrate alembic current --check-heads
deny hq_app personal_hq 'DELETE FROM alembic_version'
sql hq_migrator personal_hq 'CREATE TABLE probe (id serial, note text)'
sql hq_app personal_hq "INSERT INTO probe(note) VALUES ('kept')"
sql n8n_user n8n 'CREATE TABLE probe AS SELECT 42 AS id'
deny hq_app personal_hq 'CREATE TABLE forbidden(i int)'
deny hq_app n8n 'SELECT 1'
deny hq_migrator n8n 'SELECT 1'
deny n8n_user personal_hq 'SELECT 1'
deny n8n_user postgres 'SELECT 1'
dc down
dc up -d --wait --wait-timeout 120 db || { dc logs --tail 40 db | sed -E "s/[a-f0-9]{64}/REDACTED/g"; exit 1; }
test "$(sql hq_app personal_hq 'SELECT note FROM probe')" = 'kept'
export COMPOSE_PROJECT_NAME="$project" HQ_ENV_FILE="$tmp/env"
archive=$(sh infra/scripts/backup.sh "$tmp")
for db in personal_hq n8n; do
  sql postgres postgres "CREATE DATABASE restored_$db"
  dc exec -T db pg_restore -U postgres -d "restored_$db" --exit-on-error --single-transaction < "$archive/$db.dump"
done
test "$(sql postgres restored_personal_hq 'SELECT note FROM probe')" = 'kept'
test "$(sql postgres restored_n8n 'SELECT id FROM probe')" = 42
echo 'Isolation, persistence and both restores passed.'
