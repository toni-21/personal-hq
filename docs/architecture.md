# Architecture

Personal HQ is a local-first, single-owner workspace. It combines a Next.js
dashboard, a FastAPI service, PostgreSQL, an Obsidian-compatible Markdown
vault, an Open WebUI assistant, and optional n8n automation. The design keeps
personal records in systems the owner controls and keeps every public surface
off the loopback interface by default.

> **Visual companion:** open [`architecture/visual-guide.html`](architecture/visual-guide.html)
> in a browser for the animated data-flow guide. It is self-contained and has
> no external assets. On GitHub, clone the repository or download the raw file
> and open it locally; the static previews are
> [light](assets/architecture-light.png) and
> [dark](assets/architecture-dark.png).

## Design principles

1. **One owner, one source of truth.** Every database row is scoped to the
   owner. The app never invents sample records.
2. **The browser is not trusted.** The Next.js server forwards allowlisted
   requests; FastAPI re-checks the session, origin, JSON content type and
   mutation header.
3. **The database is private.** Only the API and migration containers join the
   internal database network. PostgreSQL has no public port.
4. **Notes stay portable.** Notes are Markdown files with YAML frontmatter, not
   rows in a proprietary store. Obsidian can edit them directly.
5. **AI is a client, not an administrator.** The assistant reads and writes
   through scoped API tools. It cannot permanently delete records, run shell
   commands or reach Docker.
6. **Small context, live truth.** The assistant gets narrow tools first, loads
   a playbook only on demand, and treats the database as authoritative.

## System context

```mermaid
flowchart LR
  Owner([Owner]) -->|browser / PWA| Web["Next.js web<br/>apps/web"]
  Web -->|same-origin proxy| API["FastAPI<br/>apps/api"]
  API -->|SQL, owner-scoped| DB[(PostgreSQL 16)]
  API -->|read / write Markdown| Vault[("Obsidian vault<br/>HQ_NOTES_DIR")]
  Web -->|iframe| OWUI["Open WebUI<br/>AI workspace"]
  OWUI -->|"Bearer HQ_AI_TOKEN<br/>/api/ai/*"| API
  OWUI -->|chat completions| Router["OpenRouter"]
  N8N["n8n<br/>optional"] -->|"Bearer HQ_AI_TOKEN<br/>/api/automation/*"| API
  N8N -->|Telegram Bot API| TG["Telegram"]
  API -->|Telegram Bot API| TG
  API -->|report summaries| Router
  API -->|memories| OWUI
  Cron["launchd / cron<br/>backup + knowledge sync"] -->|docker exec, files| DB
  Cron -->|encrypted archive| Backup[("local + off-device backup")]
```

## Request path

```mermaid
sequenceDiagram
  autonumber
  participant B as Browser
  participant W as Next.js server
  participant A as FastAPI
  participant P as PostgreSQL
  B->>W: GET /api/endeavours
  W->>W: host + origin check, allowlist
  W->>A: forward cookie hq_session
  A->>A: trusted origin, JSON, X-HQ-Request
  A->>P: owner-scoped query
  P-->>A: rows
  A-->>W: JSON, Cache-Control: no-store
  W-->>B: JSON, private headers
```

The browser never receives the API port. The Next.js route handlers under
`apps/web/app/api/` are a policy boundary: they retain only the `hq_session`
cookie, add the CSRF header for mutations, cap request bodies at 320 KiB,
time out upstream calls, and return a private error when the API is down.

## AI request path

```mermaid
sequenceDiagram
  autonumber
  participant O as Owner
  participant U as Open WebUI
  participant T as Personal HQ tool
  participant A as FastAPI /api/ai
  participant P as PostgreSQL
  O->>U: "Plan next week"
  U->>U: choose model + system prompt
  U->>T: list_playbooks / read_playbook
  T->>A: GET /api/ai/playbooks
  A-->>T: compact index or one body
  U->>T: due_tasks / this_week / get_focus
  T->>A: Bearer HQ_AI_TOKEN
  A->>P: owner-scoped read
  P-->>A: live rows
  A-->>T: JSON
  T-->>U: tool result
  O->>U: "Create the task"
  U->>T: create_item (after confirmation)
  T->>A: POST /api/ai/items
  A->>P: validated write + ai_audit row
  A-->>U: success
```

The Open WebUI tool is a thin HTTP client. It has no database credentials and
no filesystem access. The AI token is the only credential it holds. The
`ai_audit` table records writes and refusals; note bodies are never copied into
the audit log.

## Automation path

```mermaid
flowchart LR
  N8N["n8n schedule"] -->|"POST /api/automation/daily"| API["FastAPI"]
  N8N -->|"POST /api/automation/weekly"| API
  N8N -->|"POST /api/automation/reminders"| API
  API -->|"deterministic Markdown"| Reports[(reports)]
  API -->|"optional summary"| OR["OpenRouter"]
  API -->|"Telegram message"| TG["Telegram"]
  N8N -->|"error workflow"| Fail["POST /api/automation/failures"]
  Fail --> Failures[(automation_failures)]
```

Reports are generated from live records, saved before any model call, and
updated with a summary if one succeeds. A failed summary never loses the
report. Automation failures are listed on the Reports page.

## Storage and trust boundaries

| Boundary | What lives there | Who can reach it |
| --- | --- | --- |
| Browser | Rendered app, PWA cache, theme hint | Owner |
| Next.js | Session proxy, static shell | Loopback / private network |
| FastAPI | Validation, business rules, AI/automation policy | Web, Open WebUI, n8n |
| PostgreSQL | Owner, Endeavours, items, finance, reports, AI audit, Telegram history | API, migrations only |
| Notes vault | Markdown files, YAML frontmatter | API mount, Obsidian, owner |
| Open WebUI | Chats, memories, model presets | Owner; API for memory sync |
| n8n | Workflow definitions and execution history | Owner; API for scheduled calls |
| OpenRouter | Model inference | API and Open WebUI |

## Repository map

```text
apps/web/                 Next.js dashboard, PWA shell and same-origin proxies
apps/api/                 FastAPI service, Alembic migrations and tests
apps/api/app/             auth, endeavours, notes, finance, travel, reports, AI
infra/                    Compose, PostgreSQL roles, launcher, scripts
integrations/openwebui/   Tool, system prompt, playbooks and setup notes
workflows/n8n/            Importable daily/weekly/reminder/failure workflows
docs/                     Architecture, operations, decisions and release notes
```

## Further detail

- [Data model](architecture/data-model.md) — tables, relationships, constraints.
- [Interfaces](architecture/interfaces.md) — HTTP routes, tools, automation contracts.
- [Automation](architecture/automation.md) — schedules, reports, Telegram and failures.
- [Stack](architecture/stack.md) — services, versions, ports, volumes and limits.
- [AI context engineering](architecture/ai-context.md) — what Personal HQ adopted from Hermes.
- [Finance and Enable Banking](finance-enable-banking.md) — ledger, CSV import and the bank adapter plan.
- [Installation](installation.md) — a fresh laptop to a working owner account.
- [VPS deployment](vps-deployment.md) — a hardened reference deployment.
- [Operations](operations.md) — backups, recovery, checks and troubleshooting.
