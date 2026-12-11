#!/bin/sh
# Run only against a fresh, randomly named project and its own volume.
set -eu
cd "$(dirname "$0")/../.."
tmp=$(mktemp -d /private/tmp/personal-hq.XXXXXXXX)
export COMPOSE_PROJECT_NAME="hqcheck$(openssl rand -hex 8)"
export HQ_API_PORT=18000 HQ_WEB_PORT=13000
unset HQ_ENV_FILE HQ_APP_PASSWORD HQ_MIGRATOR_PASSWORD N8N_DB_PASSWORD POSTGRES_PASSWORD
git ls-files -z --cached --others --exclude-standard > "$tmp/files"
tar -cf - --null -T "$tmp/files" | tar -xf - -C "$tmp"
cd "$tmp"
test ! -e .env
dc() { docker compose --env-file .env -f infra/docker-compose.yml -p "$COMPOSE_PROJECT_NAME" "$@"; }
make init-env
trap 'dc down -v --rmi local' EXIT
make up
make smoke
dc exec -T db psql -U hq_migrator -d personal_hq -v ON_ERROR_STOP=1 -c 'CREATE TABLE restart_probe AS SELECT 42 AS id'
make down
make up
make smoke
test "$(dc exec -T db psql -U hq_app -d personal_hq -Atc 'SELECT id FROM restart_probe')" = 42
dc stop db
test "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:18000/health)" = 200
for url in 18000/ready 13000/api/status; do
  test "$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$url")" = 503
done
dc up -d --wait db
make smoke
echo 'Fresh startup, persistence, outage handling and recovery passed.'
