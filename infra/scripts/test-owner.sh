#!/bin/sh
# Always use disposable credentials, ports, browser storage and database.
set -eu
cd "$(dirname "$0")/../.."
tmp=$(mktemp -d)
export COMPOSE_PROJECT_NAME="hqowner$(openssl rand -hex 8)"
export HQ_API_PORT=18001 HQ_WEB_PORT=13001 HQ_TEST_ENV="$tmp/env"
export HQ_WEB_ORIGIN="http://127.0.0.1:$HQ_WEB_PORT"
export HQ_ALLOWED_HOSTS="localhost,127.0.0.1,api"
unset HQ_APP_PASSWORD HQ_MIGRATOR_PASSWORD N8N_DB_PASSWORD POSTGRES_PASSWORD
dc() { docker compose --env-file "$HQ_TEST_ENV" -f infra/docker-compose.yml -p "$COMPOSE_PROJECT_NAME" "$@"; }
sh infra/scripts/init-env.sh "$HQ_TEST_ENV"
# Never point the browser proof at the real vault.
mkdir -p backups
notes=$(mktemp -d "$PWD/backups/notes-test.XXXXXX")
export HQ_NOTES_DIR="$notes"
chmod 0777 "$notes"
printf '# Personal HQ notes\n\nA disposable test vault.\n' > "$notes/Welcome.md"
trap 'dc down -v --rmi local; rm -rf "$notes"; rm -rf "$tmp"' EXIT
dc up --build -d --wait --wait-timeout 180
node infra/scripts/test-owner.cjs
