#!/bin/sh
set -euC
umask 077
file=${1:-.env}
{
  for key in HQ_APP HQ_MIGRATOR N8N_DB POSTGRES; do
    value=$(openssl rand -hex 32)
    printf '%s_PASSWORD=%s\n' "$key" "$value"
  done
  printf 'HQ_AI_TOKEN=%s\n' "$(openssl rand -hex 32)"
  printf 'N8N_ENCRYPTION_KEY=%s\n' "$(openssl rand -hex 32)"
  printf 'HQ_WEB_ORIGIN=http://localhost:3100\n'
  printf 'NEXT_PUBLIC_HQ_AI_URL=\n'
  printf 'OPEN_WEBUI_PUBLIC_URL=http://127.0.0.1:3000\n'
  printf 'HQ_WEB_PORT=3100\n'
  printf 'HQ_ALLOWED_HOSTS=localhost,127.0.0.1,api\n'
  printf 'HQ_API_PORT=8000\n'
  printf 'HQ_TIMEZONE=Europe/London\n'
  printf 'HQ_N8N_PORT=5678\n'
  printf 'HQ_NOTES_DIR=%s\n' "$HOME/Documents/PersonalHQNotes"
  printf 'HQ_VAULT_NAME=PersonalHQNotes\n'
  printf 'FINANCE_BANK_SYNC_ENABLED=false\n'
  printf 'FINANCE_SYNC_INTERVAL_HOURS=12\n'
} > "$file"
