# Installation and setup

This guide takes a fresh checkout to a working, private Personal HQ on a laptop.
The core app needs Docker and Make. The AI workspace and automation are optional
and are added after the core works.

> **Keep it private.** The default stack binds every service to
> `127.0.0.1`. Do not expose these ports to a network or the internet. For a
> public deployment, read the [VPS deployment guide](vps-deployment.md) first.

## What you need

- macOS, Linux, or Windows with Docker Desktop and the Compose plugin.
- `make`, `git`, `openssl`, and Python 3 for the host-side check scripts.
- Node 22 and Python 3.12 only if you are developing the app on the host.
- About 4 GB of free memory for the core stack; 6 GB if Open WebUI runs too.
- Optional: an OpenRouter API key for the AI workspace, reports summaries and
  Telegram assistant.
- Optional: a Telegram bot token and the owner chat id.

No cloud account, domain or public certificate is required for local use.

## 1. Clone

```sh
git clone https://github.com/toni-21/personal-hq.git personal-hq
cd personal-hq
```

Keep the checkout outside any folder that a web server publishes.

## 2. Create local secrets

```sh
make init-env
```

This creates `.env` with independent random database passwords, an AI token and
an n8n encryption key, and refuses to overwrite an existing file. It also sets
`HQ_WEB_PORT=3100`, `HQ_API_PORT=8000`, `HQ_TIMEZONE`, and the default notes path
`~/Documents/PersonalHQNotes`.

Check the file is private:

```sh
ls -l .env
```

It should be readable only by you. Never commit it, paste it into a chat, or
include it in a screenshot.

| Variable | Meaning |
| --- | --- |
| `HQ_APP_PASSWORD` | Runtime database role (`hq_app`) |
| `HQ_MIGRATOR_PASSWORD` | Migration role (`hq_migrator`) |
| `POSTGRES_PASSWORD` | PostgreSQL superuser |
| `N8N_DB_PASSWORD` | n8n database role |
| `HQ_AI_TOKEN` | Bearer token for Open WebUI, n8n and Telegram |
| `N8N_ENCRYPTION_KEY` | n8n credential encryption; back it up |
| `HQ_NOTES_DIR` | Host path mounted at `/notes` |
| `HQ_WEB_PORT` | Dashboard port, default `3100` |
| `HQ_API_PORT` | Loopback API port, default `8000` |
| `HQ_TIMEZONE` | Container time zone, default `Europe/London` |
| `HQ_TELEGRAM_*` | Optional Telegram bot and owner chat id |

## 3. Start the core stack

```sh
make up
```

This builds the API and web images, starts PostgreSQL, applies migrations, and
waits for readiness. The first build downloads dependencies and can take several
minutes. Later starts reuse the database and apply only new migrations.

```sh
make status
make smoke
```

Open **http://localhost:3100**. The API is on `http://127.0.0.1:8000` for
diagnostics only; the browser never needs it.

## 4. Create the owner

In a private terminal:

```sh
make setup-code
```

Paste the one-time code into the setup page, then choose a username and a
password. Any non-empty password is accepted; use a long one from a password
manager. The code expires after 15 minutes and the page closes registration once
the owner exists.

Open **Settings** and set your display name, theme, date format and time zone.
The time zone controls due dates, commitment weeks and report periods.

If you lose the password:

```sh
make reset-password
```

This revokes every session. If setup is pending, issue a fresh code with
`make setup-code`.

## 5. Notes vault

Notes are plain Markdown. The default vault is
`~/Documents/PersonalHQNotes`; create it if it does not exist:

```sh
mkdir -p "$HOME/Documents/PersonalHQNotes"
```

Set `HQ_NOTES_DIR` in `.env` to use another folder, then `make up` again. New
notes are written under `Personal HQ/`. Open the vault in Obsidian or any
Markdown editor. No plugin is required.

The API mounts the vault read-write. If the folder is read-only, notes can still
be read but create and edit are disabled. Deleting an Endeavour or item never
deletes a note file.

## 6. Add the AI workspace (optional)

The AI panel uses Open WebUI. Start the core stack first so the
`personal-hq_default` Docker network exists.

```sh
make openwebui
```

This starts Open WebUI at **http://127.0.0.1:3000** and joins it to the Personal
HQ network. It reads `HQ_AI_TOKEN` and `HQ_WEB_ORIGIN` from `.env`. If you already
run Open WebUI elsewhere, keep your existing deployment and make sure it can
reach `http://api:8000` and uses the same token.

Finish Open WebUI's first-run owner setup, then:

1. **Workspace → Tools → New Tool.** Paste
   [`integrations/openwebui/personal_hq_tools.py`](../integrations/openwebui/personal_hq_tools.py)
   and save.
2. Open the tool's Valves and confirm `HQ_AI_URL=http://api:8000`,
   `HQ_AI_TOKEN` and your Personal HQ origin (`http://localhost:3100`).
3. **Settings → Account → API Keys.** Create a key and put it in `.env` as
   `OPEN_WEBUI_API_KEY`. Set `OPEN_WEBUI_PUBLIC_URL=http://127.0.0.1:3000` too.
   This lets Personal HQ sync the knowledge base and the Memory page.
4. **Workspace → Models → New Model.** Create the two base models:
   - **Personal HQ** — base `deepseek/deepseek-v4.1-flash-1017`
   - **Personal HQ Deep** — base `openai/gpt-6-luna-pro`

   Use [`integrations/openwebui/personal_hq_prompt.md`](../integrations/openwebui/personal_hq_prompt.md)
   as the system prompt for both, attach the Personal HQ tool, and keep the same
   settings.
5. Create the manual presets:

   ```sh
   python3 infra/scripts/configure_openwebui_modes.py
   ```

   This creates **Economy**, **Balanced** and **Deep Work** only if they are
   missing. It does not overwrite an existing preset.

The assistant sees the playbook index and loads one body only when a task
matches. Edit playbooks in `integrations/openwebui/playbooks/`, review the
change, then rebuild the API (`make up`). The assistant cannot rewrite them.

### OpenRouter budget

Put the same OpenRouter key in `.env` as `OPENROUTER_API_KEY` and in Open WebUI.
The panel shows month-to-date spend against
`HQ_AI_MONTHLY_BUDGET_GBP` (default £5). The **hard stop** is the monthly limit
on the OpenRouter key itself. Set that limit in the OpenRouter dashboard; a
warning in the app cannot stop a call.

## 7. Add automation (optional)

n8n is in the `automation` Compose profile and starts with `make up`.

1. Open **http://127.0.0.1:5678** and finish the one-time owner setup.
2. Import the workflows:

   ```sh
   make n8n-import
   ```

3. Activate `hq-daily`, `hq-weekly` and `hq-reminder`.
4. Do **not** activate `hq-failure`. It is an Error Trigger and is referenced by
   the other workflows as their error workflow. n8n rejects activation because
   it has no normal start node. Use **Execute Workflow** to send a test failure.

The workflows read `HQ_API_URL`, `HQ_WEB_ORIGIN` and `HQ_AI_TOKEN` from the n8n
container. The times are 07:30 daily, Sunday 17:00 for reminders and Sunday
18:00 for the weekly review, in `HQ_TIMEZONE`.

## 8. Add Telegram (optional)

Create a bot with BotFather, get your own chat id, and set:

```dotenv
HQ_TELEGRAM_BOT_TOKEN=...
HQ_TELEGRAM_CHAT_ID=...
```

Then `make up` again. The bot accepts messages only from that chat id. The
Sunday reminder is sent by n8n through the API; the bot itself is for
conversation and live record changes.

## 9. Install the PWA

Open **http://localhost:3100** in Safari and choose **Add to Dock**, or in
Chrome/Edge choose **Install app**. The app gets its own window and icon. The
service worker caches the shell and shows an offline page; API responses are
never cached.

The optional desktop launcher stores the checkout path:

```sh
make launcher
```

Run it again if the repository moves.

## 10. Verify

```sh
make check       # formatting, types, unit tests, launcher/n8n scripts
make smoke       # live API, web and database readiness
make test-db     # disposable migration, role, persistence and restore tests
```

On macOS, the browser proof uses a disposable stack and a temporary Chrome
profile:

```sh
QA=$(mktemp -d)
npm install --prefix "$QA" --ignore-scripts playwright-core@1.65.2 axe-core@4.14.1
NODE_PATH="$QA/node_modules" sh infra/scripts/test-owner.sh
```

See [operations](operations.md) for the full check list, backups and recovery.

## 11. Updating

```sh
git pull
make backup
make up
make check
```

Read the migration notes before a schema change. The migration container exits
successfully after applying revisions; that is expected. Never delete the
`personal-hq_pgdata` volume to fix a connection error.

To change a port, update `.env` and `make up`, then use the new address in the
browser. The origin allowlist follows `HQ_WEB_PORT`.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| `make up` says a password is missing | Run `make init-env`; never copy another machine's `.env` |
| Port already in use | Set `HQ_WEB_PORT` and `HQ_API_PORT` in `.env`; change both |
| Dashboard loads but says not ready | `make status`; inspect `make` logs privately; check `GET /ready` |
| Notes are read-only | Check `HQ_NOTES_DIR` exists and is writable by the API user |
| AI panel is blank | Is Open WebUI on `127.0.0.1:3000`? Is it on `personal-hq_default`? |
| Tool calls fail with 401 | `HQ_AI_TOKEN` differs between `.env` and Open WebUI |
| Memory page is unavailable | Open WebUI is down or `OPEN_WEBUI_API_KEY` is missing |
| Telegram does not answer | Token, chat id, and that the API restarted after setting them |
| n8n import duplicates | Delete the old Personal HQ workflows first |

## Security checklist

- Keep `.env` private and out of Git.
- Keep all ports on loopback unless you have completed the VPS guide.
- Do not run untrusted browser extensions against the app origin.
- Back up `N8N_ENCRYPTION_KEY`; losing it loses stored n8n credentials.
- Save the encrypted-backup passphrase in a password manager.
- Review the OpenRouter key limit and the AI spend badge.
- Treat the AI token like a password. Rotate it in `.env` and Open WebUI
  together.
- Do not give the AI shell, Docker or repository access. It does not need it.

## Next

- [Architecture](architecture.md) — how the system fits together.
- [Data model](architecture/data-model.md) — tables and relationships.
- [Interfaces](architecture/interfaces.md) — routes, tools and contracts.
- [Automation](architecture/automation.md) — reports, n8n and Telegram.
- [Operations](operations.md) — backups, recovery and checks.
- [VPS deployment](vps-deployment.md) — HTTPS and a hardened host.
