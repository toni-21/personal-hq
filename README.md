# Personal HQ

A private, local-first life operating system for one person: projects, goals,
tasks, commitments, notes, money, travel, reports and an AI assistant that can
read and change the same records you see.

Personal HQ is not a SaaS and does not pretend to be multi-tenant. It runs on
your own machine, keeps the database on a private Docker network, and keeps
your notes as plain Markdown in a vault you already own.

[Architecture](docs/architecture.md) · [Installation](docs/installation.md) ·
[Visual guide](docs/architecture/visual-guide.html) · [Operations](docs/operations.md) ·
[VPS deployment](docs/vps-deployment.md)

[![Personal HQ architecture](docs/assets/architecture-preview.png)](docs/architecture/visual-guide.html)

## What it does

- **Endeavours** — flat life areas with goals, projects, milestones, tasks and
  weekly commitments under a validated parent tree.
- **Notes** — an Obsidian-compatible Markdown vault, with tags, Endeavour links,
  search, conflict-safe editing and Learning/Research filters. Notes are the
  knowledge surface; there is no separate knowledge silo.
- **Daily and weekly reports** — generated from live records, saved before any
  AI summary, with automation failures on the same page.
- **Finance** — a bank-ready ledger with manual entries, CSV statement import,
  pending/refund-aware budgets, category review, savings goals and read-only
  Enable Banking sandbox sync.
- **Life & Travel** — trips and social plans, travellers, visa state,
  document checklists and day-by-day itineraries.
- **AI workspace** — Open WebUI in a resizable panel with live, scoped tools.
  The assistant can create and edit records after confirmation, read Finance
  aggregates, manage Travel plans and generate reports. It cannot change
  Finance records, delete permanently, read the database password or reach the
  shell.
- **Memory** — review what Open WebUI remembers without creating a second copy.
- **Automation** — optional n8n workflows for daily, weekly and reminder jobs.
- **Telegram** — optional owner-only assistant and commitment reminders.
- **PWA** — installable standalone app with an offline shell.

## Stack

| Layer | Choice |
| --- | --- |
| Web | Next.js 16, React 19, TypeScript, hand-written CSS |
| API | FastAPI, Python 3.12, SQLAlchemy, Pydantic, Alembic |
| Data | PostgreSQL 16, plain `postgres:16` |
| Notes | Markdown + YAML frontmatter, Obsidian-compatible |
| AI | Open WebUI + OpenRouter, scoped HTTP tools |
| Automation | n8n, optional |
| Packaging | Docker Compose, loopback-only defaults |

The AI layer uses a small, reviewed playbook library and progressive disclosure
rather than a giant system prompt. See
[AI context engineering](docs/architecture/ai-context.md).

## Quick start

Requirements: Docker Desktop (or Docker Engine + Compose), Make, Git, OpenSSL,
and Python 3 for the host checks.

```sh
git clone https://github.com/toni-21/personal-hq.git personal-hq
cd personal-hq
make init-env
make up
```

Open **http://localhost:3100**. Create the owner in a private terminal:

```sh
make setup-code
```

Then open **Settings** and set your name, theme, date format and time zone.
Stop with `make down`; the database volume is preserved.

The AI workspace and automation are optional:

```sh
make openwebui   # Open WebUI at http://127.0.0.1:3000
make n8n-import  # after n8n owner setup at http://127.0.0.1:5678
```

The full path, including the AI tool and model presets, is in
[Installation](docs/installation.md).

## Security

Personal HQ is a single-owner system and a high-value target for anyone with
access to your machine or Docker socket.

- Every service binds to `127.0.0.1` by default.
- PostgreSQL is on an internal network with no published port.
- The browser only talks to Next.js; the API is not exposed to it.
- Mutations require a trusted origin, JSON and `X-HQ-Request`.
- Sessions are HttpOnly, SameSite=Lax and scoped to `/api`.
- The AI token is a service credential, never a browser credential.
- The AI has no shell, Docker, repository or permanent-delete access.
- `.env`, backups, the notes vault and Open WebUI data are private.

Read the [security policy](SECURITY.md) before reporting a vulnerability. Do
not open a public issue for a secret or an exploitable finding. For a public
deployment, use [VPS deployment](docs/vps-deployment.md), not a port forward.

## Development

```sh
make setup
make check
make test-db
make smoke
```

`make check` covers formatting, linting, strict typing, API tests, web tests and
the launcher/mode/n8n scripts. `make test-db` uses a disposable project for
migration, role, persistence and restore checks. Browser proof:

```sh
QA=$(mktemp -d)
npm install --prefix "$QA" --ignore-scripts playwright-core@1.65.2 axe-core@4.14.1
NODE_PATH="$QA/node_modules" sh infra/scripts/test-owner.sh
```

See [Contributing](CONTRIBUTING.md) and [Operations](docs/operations.md) for
the full verification and recovery workflow.

## Repository layout

```text
apps/web/                 Next.js dashboard, PWA shell and same-origin proxies
apps/api/                 FastAPI service, migrations and tests
infra/                    Compose, database roles, launcher and scripts
integrations/openwebui/   Tool, prompt, playbooks and sample compose
workflows/n8n/            Importable automation exports
docs/                     Architecture, operations, decisions and release notes
```

## Status

Local-first, single-owner release. The core stack is stable and tested. VPS
deployment is documented but not executed by the maintainers. The roadmap keeps
AI gateway routing, owned memory/embeddings, uptime monitoring and a multi-user
model deliberately deferred.

## License

Personal HQ code is MIT. See [LICENSE](LICENSE). Third-party services and images (Open WebUI, n8n, PostgreSQL, Next.js and others) keep their own licenses.
