# Local operations

Run commands from the repository root with Docker Desktop running.

- On first setup run `make init-env` once. It creates a private .env with independent random passwords and refuses to overwrite existing settings.
- Run `make up` to build the stack, apply migrations and wait for readiness. Use `make status` to inspect it.
- Run `make down` to remove containers while preserving the named volume. Never add the volume deletion flag to a normal shutdown.
- Run `make test-db` to exercise a separate temporary project. Only its disposable volume is removed.
- Run `make backup` before migrations. The scheduled encrypted copy runs nightly to iCloud Drive; see Encrypted off-device backups. Local `make backup` dumps are unencrypted.

## Owner access and recovery

Run `make setup-code` from a private terminal after startup. Each code replaces the previous one and expires in 15 minutes. Enter it only on the local setup page. Registration closes when the owner account exists. Usernames are matched case-insensitively. Five failed attempts trigger a one-minute cooldown.

Use the same hostname each time. localhost and 127.0.0.1 have separate cookies. Sessions last until you sign out or reset the password; there is no idle logout. Clearing browser data also removes access on that browser. Sign out on shared devices.

If you forget the password or lose a device, run `make reset-password` and enter the new password twice at the hidden prompts. This revokes every session. If you forget the username, inspect it privately with `docker compose --env-file .env -f infra/docker-compose.yml exec db psql -U hq_migrator -d personal_hq -c 'SELECT username FROM owner_account'`.

Endeavours are flat life-area containers stored per owner. General is always present and cannot be renamed, archived or deleted; it holds standalone items. Archive is the normal removal. **Delete permanently** removes a container and all its items, or an item and its descendants, and cannot be undone. The confirmation states the count first. The AI model can archive but cannot permanently delete. Use New endeavour for the container, then Add item inside it. The kind picker only offers children valid for the current parent: Goals and Projects at the container level, Milestones under a Goal or Project, and Tasks or Commitments under the container, a Goal, a Project or a Milestone. Archiving hides a container or item without deleting it; enable Show archived in the sidebar to restore it.

Commitments require a weekly target. Check in for today only; a week below target is missed and resets the streak. Links connect two nodes in both directions without changing either node's home. The Overview is derived from the same records and never contains sample personal data.

Anyone with Docker administration rights can reset the owner password. Protect your Mac login and lock the screen when away. Backups contain sensitive authentication records. After restoring a backup, reset the password before normal use to invalidate restored sessions. If setup is pending, issue a fresh setup code. Downgrading below migration 0002 removes owner records.

## Encrypted off-device backups

`infra/scripts/backup-encrypted.sh` stages a database dump, includes `.env` and the `HQ_NOTES_DIR` vault when present, encrypts the bundle with AES-256-CBC and PBKDF2, writes `backups/encrypted/`, and copies the archive to `~/Library/Mobile Documents/com~apple~CloudDocs/PersonalHQ-Backups`. It keeps 30 local archives and prunes iCloud best-effort. The iCloud copy is the off-device copy.

The passphrase is stored in the login Keychain as service `personal-hq-backup`, account `backup`. Save it in your password manager now:

```sh
security find-generic-password -w -s personal-hq-backup -a backup
```

Losing that passphrase makes every encrypted archive unrecoverable. The key is never stored inside the archive.

A LaunchAgent at `~/Library/LaunchAgents/com.personalhq.backup.plist` runs the script daily at 03:15. Docker Desktop must be running. If the Mac is asleep at 03:15, launchd runs the missed job when it wakes. Run it manually with `sh infra/scripts/backup-encrypted.sh`; the log is `backups/launchd.log`.

Restore by decrypting to a temporary archive, extracting it, and restoring the dump:

```sh
openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 \
  -in "$HOME/Library/Mobile Documents/com~apple~CloudDocs/PersonalHQ-Backups/<archive>.tar.gz.enc" \
  -out /tmp/personal-hq-restore.tar.gz
mkdir -p /tmp/personal-hq-restore
tar -xzf /tmp/personal-hq-restore.tar.gz -C /tmp/personal-hq-restore
pg_restore -U postgres -d personal_hq --exit-on-error --single-transaction \
  /tmp/personal-hq-restore/personal_hq.dump
```

The extracted `.env` is the configuration that matches the dump. Delete the temporary files after recovery.

## AI workspace and knowledge

Open WebUI runs at `http://127.0.0.1:3000` and is embedded in the app's right-hand panel. It joins `personal-hq_default`; no terminal, privileged container or repository access is part of the AI setup. Start it with `make openwebui`; the sample Compose file is `integrations/openwebui/docker-compose.yml`. See `integrations/openwebui/README.md` for the tool, prompt, playbook and model setup.

`HQ_AI_TOKEN` in `.env` authenticates the AI tool API. The Open WebUI container receives the same token from its own `.env`. Treat it like a password. The API refuses requests without it.

`infra/scripts/export-knowledge.py` writes `knowledge/hq/tree.md`, `tasks.md`, `commitments.md` and weekly reviews under `knowledge/hq/weeks/`. Current snapshots are overwritten; weekly reviews are pruned after 52 weeks. `knowledge/` is gitignored and contains private data.

`infra/scripts/sync-knowledge.py` updates the **Personal HQ** knowledge base in Open WebUI by filename, reuses the existing file id, and removes files that no longer exist locally. It needs `OPEN_WEBUI_PUBLIC_URL` and `OPEN_WEBUI_API_KEY` in `.env`. The LaunchAgent runs `infra/scripts/update-knowledge.sh` daily at 03:45; the log is `backups/knowledge.log`. The live AI tools are authoritative if the export, sync, or Open WebUI is unavailable.

### Model modes

Open WebUI provides three manual presets: **Economy** (`hq-economy`, Gemini 3.1 Flash Lite), **Balanced** (`hq-balanced`, DeepSeek V4.1 Flash) and **Deep Work** (`hq-deep`, GPT-6 Luna Pro). `infra/scripts/configure_openwebui_modes.py` creates them idempotently from the existing Personal HQ models; it needs `OPEN_WEBUI_API_KEY` in `.env`.

Modes are selections in the model menu, not automatic task routing. There is no Personal HQ gateway, per-call usage ledger or per-category budget: Open WebUI keeps chats and per-message usage, and the single OpenRouter key limit is the only hard stop. Those gateway features remain deferred.

The assistant also has short operator playbooks for daily review, weekly review, planning, research-to-notes, finance and travel. It loads the index, then one body only when the task matches. The playbooks are reviewed in Git; the assistant cannot rewrite them. See `docs/architecture/ai-context.md` for the design and the Hermes comparison.

Page tools are deliberately scoped. Finance is read-only (`get_finance_overview`, `search_finance_transactions`). Travel plans can be read and, after confirmation, created or edited. Reports can be listed and, after confirmation, generated. The assistant cannot change budgets, accounts, transaction categories or memory.

For a remote deployment, set `HQ_WEB_ORIGIN=https://your-host`, `HQ_ALLOWED_HOSTS=localhost,127.0.0.1,api,your-host` and `NEXT_PUBLIC_HQ_AI_URL=https://ai.your-host` before rebuilding the web image. The web build bakes the AI URL; changing it requires `make up`, not just a restart.

### AI spending

The AI panel header shows month-to-date OpenRouter spend against a £5 budget, with warnings at 50%, 75% and 90% and an over-budget state. `OPENROUTER_API_KEY` in `.env` must match the OpenRouter key configured in Open WebUI. It is read server-side only and never sent to the browser. `HQ_AI_MONTHLY_BUDGET_GBP` sets the display budget and `HQ_GBP_USD_RATE` converts the provider's USD figures. The badge reads `GET https://openrouter.ai/api/v1/key`, caches the result for five minutes and serves stale data for up to an hour if the provider is unavailable.

The hard stop is the per-key monthly limit in OpenRouter, not Personal HQ. Set that limit in the OpenRouter dashboard (use `round(HQ_AI_MONTHLY_BUDGET_GBP × HQ_GBP_USD_RATE, 2)` if you want the display budget and the provider limit to agree) and enable a monthly reset. Rotate the key in Open WebUI and `.env` together; the app warning cannot stop a call.

## Finance ledger

Finance supports manual income, expense and saving entries, monthly category budgets, accounts, savings goals and CSV statement import. Accounts hold a nickname, bank, holder, type, currency, sort code and only the last four account digits. They can be edited or deleted, and the page can show all accounts or one account; budgets stay explicitly global.

CSV import detects common bank header aliases locally, normalises dates and debit/credit columns, and ignores account numbers, sort codes, card numbers, IBANs, addresses and balances. If the headers are unfamiliar, **Map headers with AI** sends only the header names, never the statement values. Imported bank facts never overwrite local categories, notes or exclusions when the same statement is imported again.

Enable Banking sandbox consent and read-only sync are implemented. The production app and UK bank pilot are **not enabled**; sync is manual through **Sync now**, and the 12-hour scheduler is not wired. Use manual entries and CSV import alongside. See [Finance and Enable Banking](finance-enable-banking.md) for the CSV format, routes and production checklist.

## Notes vault

Notes are plain Markdown in a local vault, opened by Obsidian or any editor. The default path is `~/Documents/PersonalHQNotes`; set `HQ_NOTES_DIR` in `.env` to change it. The API mounts that folder writable at `/notes`, and `HQ_VAULT_NAME` supplies the Obsidian vault name for deep links. The Notes page lists and searches `.md` files and opens them with `obsidian://`; `.obsidian`, `.trash` and hidden files are ignored.

New notes are written to `Personal HQ/` inside the vault, with an H1 title and YAML frontmatter recording tags and the linked Endeavour or item. Editing saves back to the same file. Each open note carries a SHA-256 ETag: if the file changed in Obsidian after it was opened, saving from Personal HQ reports a conflict and asks you to reload instead of overwriting the Obsidian change. Deleting an Endeavour or item removes only the link; the note file stays in the vault and its missing parent is shown on the Notes page. If the mount is read-only, notes can still be opened but New note and Edit are disabled and write requests fail with HTTP 503.

No Obsidian plugin is required. The **Local REST API** community plugin is optional later if live two-way editing is wanted; the first integration is file-based. The AI can create and edit notes through the same vault, but it has no tool to delete notes and cannot permanently delete Endeavours or items; archive is the normal removal. The nightly knowledge job also syncs vault notes into the Personal HQ Open WebUI knowledge base.

The Notes page is the knowledge surface. Notes can carry the reserved tags `learning` and `research`, freeform tags and the existing Endeavour/item links. The filter bar shows All, Learning, Research and an Endeavour selector; the search still covers title, tags, path and body. Tags live in the note frontmatter, so they remain portable and Obsidian-native.

## Memory

Open WebUI extracts memories automatically. Personal HQ's Memory page lists, searches, adds, edits and deletes them through the Open WebUI API. `OPEN_WEBUI_API_KEY` stays on the server; the browser only sees the owner-session proxy. If Open WebUI is down, the page says memory is unavailable rather than showing an empty list.

There is no second copy in Personal HQ: no memory tables or full-text index, and no citations. Those belong to the deferred Personal HQ-owned memory work. Open WebUI remains the source of truth for what the assistant remembers.

## Reports

The Reports page generates a **daily briefing** and **weekly review** from current tasks, commitments, check-ins and completions. The deterministic Markdown is saved; if `HQ_REPORT_MODEL` is set (default `deepseek/deepseek-v4.1-flash`), a short AI summary is added and its cost recorded. A failed summary never loses the report. Automation failures are listed in the same page.

There is no push, email or Telegram delivery of reports. Reports and failures are visible in the app.

## Automation (n8n)

n8n runs at `http://127.0.0.1:5678` as part of `make up` (Compose profile `automation`). Finish its one-time owner setup in the browser. `N8N_ENCRYPTION_KEY` in `.env` must be backed up; losing it loses stored n8n credentials. Existing installs upgrading from Phase 3 must add `N8N_ENCRYPTION_KEY` (and `HQ_TIMEZONE`, `HQ_N8N_PORT`) to `.env` before `make up`; do not rerun `make init-env`, because it rewrites the database passwords. Keep `HQ_TIMEZONE` aligned with the owner Settings time zone.

The Reports header has an **n8n** link at `http://<current host>:5678`; it is also available directly. `make n8n-import` imports `daily-briefing`, `weekly-review`, `commitment-reminder` and `failure-alert`. Activate the workflows after import. Daily/weekly call `POST /api/automation/daily` and `/weekly`; Sunday 17:00 reminders call `/api/automation/reminders` for commitments short of their weekly target. `failure-alert` is assigned as their error workflow. Do not activate the failure workflow itself; n8n rejects Error Trigger workflows because they have no normal start node. It runs when a referenced workflow fails.

### Telegram

`HQ_TELEGRAM_BOT_TOKEN` and `HQ_TELEGRAM_CHAT_ID` enable the bot. Only that chat ID is accepted; other chats are ignored. Message the bot to talk to the Personal HQ assistant; it uses OpenRouter tool calling and live tools for Endeavours, items, commitments, notes, trips/social plans and read-only finance, with conversation history stored in PostgreSQL. Travel can be created or edited after confirmation; finance is read-only. If OpenRouter is unreachable it replies that the assistant is unavailable.

To find the chat ID, message the bot and read `getUpdates` from the Bot API, or use a Telegram ID helper. The bot only accepts the configured owner chat ID. End-of-week reminders are sent by n8n calling the reminder endpoint; only active commitments below their weekly target are included. No Telegram message is sent when every commitment is met.

The workflows read `HQ_API_URL`, `HQ_WEB_ORIGIN` and `HQ_AI_TOKEN` from the n8n container environment. Keep n8n on loopback. Execution history is pruned after 14 days.

## Installable app (PWA)

Open `http://localhost:3100` in Safari and use **Add to Dock**, or in Chrome/Edge use **Install app**. The app opens standalone with its own icon and no browser chrome. It has a manifest, 192/512 icons, a standalone display mode, theme colour and a service worker. The service worker caches the shell and shows `offline.html` when the stack is unreachable; API requests are never cached.

The browser proof checks the manifest, icons and service-worker registration, and runs axe accessibility scans on the app pages. Physical screen-reader and device testing is still required. Reinstalling the app after a UI change is normally unnecessary because the service worker is network-first.

## Desktop launcher

`make launcher` installs `~/Desktop/Personal HQ.app`. A click starts Docker Desktop if it is not running, runs `make up`, waits for the stack to become healthy and opens `http://localhost:<HQ_WEB_PORT>`. Open WebUI comes back with the stack through its own `restart: unless-stopped` policy.

The launcher writes to `~/Library/Logs/PersonalHQ/launcher.log`. A failure shows a dialog with the log path and a **Show log** button. There is no LaunchAgent and no background process between clicks. Remove the app with Finder; rerun `make launcher` if the repository moves, because the bundle stores the checkout path.

## Recovery rehearsal

Use a fresh isolated project with the same roles. From the repository root set BACKUP to the directory printed by make backup. The following restores into new scratch databases. Use fresh names for repeated runs. Do not point applications at scratch databases, which lack the original database-level access restrictions.

```sh
set -e
dc() { docker compose --env-file .env -f infra/docker-compose.yml exec -T db "$@"; }
for db in personal_hq n8n; do
  dc createdb -U postgres "restore_$db"
  dc pg_restore -U postgres --exit-on-error --single-transaction -d "restore_$db" < "$BACKUP/$db.dump"
  dc psql -U postgres -d "restore_$db" -c '\dt'
done
```

Compare expected rows and permissions before planning any cutover. Database dumps require existing roles. They do not include passwords.

## Safe fresh start

Initialisation SQL runs only on an empty volume. Changing .env alone does not rotate existing database passwords. If bootstrap fails, inspect logs privately. To test a fresh volume without deleting data, stop the stack and run `COMPOSE_PROJECT_NAME=personal-hq-fresh make up`. Use the same override for subsequent commands on that project. Return to the original project by omitting the override.

The database is internal to Docker. Use hq_migrator for schema changes and hq_app for runtime queries. Review default table grants when adding sensitive tables or migration metadata. Docker administrators can read container credentials. Do not share raw Compose configuration or inspection output.

## Resource use and cleanup

The running Personal HQ containers use roughly 1.3 GB total: web ~55 MB, API ~70 MB, Postgres ~40 MB, n8n ~260 MB and Open WebUI ~860 MB. Compose caps the core services at 512 MB each, Postgres and n8n at 768 MB, and Open WebUI at 1.5 GB.

On a 16 GB Mac the Docker Desktop VM defaults to 7.75 GB. Set **Docker Desktop → Settings → Resources → Memory** to 4–5 GB unless a large production build is running; the containers and normal Next.js builds fit comfortably. Apply and restart Docker Desktop after changing it.

`make prune` removes dangling images, old build cache and stale `hqtest*` images. It does not remove active images or volumes. Run `docker system df` to see growth. The Open WebUI volume is about 1.1 GB of live data; keep it. Old `open-terminal` and `open-webui_open-terminal*` volumes are unused and were removed.

Do not run `docker volume prune` or `docker image prune -a` while a rollback image/volume is still needed; those are destructive.

## Application checks

The migration container exits successfully after applying Alembic revisions. This is expected. The API runs under the restricted application role. Check these URLs after startup.

- http://127.0.0.1:8000/health checks the API process.
- http://127.0.0.1:8000/ready checks database access and the migration table.
- http://127.0.0.1:3100/health checks the dashboard process.
- http://127.0.0.1:3100/api/status checks the dashboard connection to the API.

Run `make backup` before schema changes. Keep migrations in apps/api/migrations/versions. To inspect the applied revision run `docker compose --env-file .env -f infra/docker-compose.yml run --rm migrate alembic current`. Rebuild with `make up` after source changes. Avoid publishing logs containing private settings.

Run `make smoke` with Python 3 to verify all four endpoints together.

## Release checks

From the repository root with Docker Desktop running, use the following checks.

| Command | Coverage |
| --- | --- |
| `make check` | Formatting, linting, type checks and unit tests after `make setup` |
| `make smoke` | Live API, dashboard and database connection |
| `python3 infra/scripts/check-security.py` | Local port bindings, .env permissions and known database passwords in repository files, the web environment and recent logs |
| `make test-db` | Isolated migration upgrade and rollback, permissions, persistence and restore |
| `sh infra/scripts/rehearse.sh` | Fresh source copy, clean startup, recreation, outage and recovery |

The rehearsal uses macOS tools, Git, curl, Python 3 and free ports 13000 and 18000. It generates independent credentials and removes only its own Docker resources. Its source copy remains under the system temporary directory. Docker build caches may be reused.

For browser checks, use Chrome and Node 22. The scripts prefer Chrome and fall back to the system Chromium; set HQ_BROWSER to a browser binary to override either. Install the test tools outside the repository and run the following in the same shell.

```sh
QA=$(mktemp -d)
npm install --prefix "$QA" --ignore-scripts playwright-core@1.65.2 axe-core@4.14.1
NODE_PATH="$QA/node_modules" sh infra/scripts/test-owner.sh
```

The script uses a disposable Compose project on ports 13001 and 18001, a generated test account and a temporary headless Chrome profile. It removes the test volume on exit. It checks both themes, three viewport widths, page search, keyboard focus and mobile navigation. Automated checks cannot establish full accessibility conformance.

## Troubleshooting

If a port is busy, export HQ_WEB_PORT and HQ_API_PORT in your shell before running both `make up` and `make smoke`. Use those ports in the browser. The default dashboard and API ports are 3000 and 8000. Port 8000 is commonly taken by other local tools, such as a terminal or model playground, so set HQ_API_PORT when the API fails to bind.

After a Docker restart, run `make up` and `make smoke`. If readiness fails, inspect `make status` and the affected service logs privately. An unavailable database should leave API health online while readiness and dashboard status return HTTP 503. Restart the database and retry. Never delete the volume to resolve a connection error.
