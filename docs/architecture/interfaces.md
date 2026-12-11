# Interfaces

Personal HQ exposes one browser-facing origin and a small number of
server-to-server contracts. The public API documentation endpoint is
intentionally disabled; this file is the maintained contract.

## Browser and web shell

The dashboard is a Next.js App Router application. It serves the page shell,
PWA assets and same-origin route handlers under `apps/web/app/api/`.

| Route | Purpose |
| --- | --- |
| `GET /` | Dashboard shell and initial state |
| `GET /health` | Web process health |
| `GET /api/status` | Returns `{ ready: boolean }` after checking FastAPI `/ready` |
| `GET /manifest.webmanifest` | PWA manifest |
| `GET /sw.js` | Service worker; never caches API responses |
| `GET /offline.html` | Offline fallback |

### Same-origin proxies

| Web route | FastAPI target | Allowed methods |
| --- | --- | --- |
| `/api/auth/{action}` | `/api/auth/{action}` | `GET` state; `POST` setup, login, logout, activity, profile |
| `/api/endeavours/...` | `/api/endeavours/...` | List/create, read, edit, archive/restore, delete |
| `/api/items/...` | `/api/items/...` | List/create, read, edit, move, archive/restore, check-in, links |
| `/api/notes/...` | `/api/notes/...` | List, read, create, edit |
| `/api/memories/...` | `/api/memories/...` | List, create, edit, delete |
| `/api/reports/...` | `/api/reports/...` | List, daily/weekly generation, failure list/resolve |
| `/api/finance/...` | `/api/finance/...` | Entries, budgets and goals |
| `/api/travel/...` | `/api/travel/...` | Trips |
| `/api/ai/usage` | `/api/ai/usage` | `GET` |
| `/api/ai/chat-link` | `/api/ai/chat-link` | `GET` |
| `/api/ai/focus` | `/api/ai/focus` | `POST`, `DELETE` |

The proxy keeps only the `hq_session` cookie, adds
`Origin`, `Content-Type: application/json` and `X-HQ-Request: 1` for writes,
caps the body at 320 KiB, times out after 15 seconds and returns
`Cache-Control: private, no-store`.

## Trust checks

Every `/api/` request passes through the FastAPI middleware:

1. Trusted host and origin (`localhost` or `127.0.0.1` on the configured port,
   or the configured HTTPS origin).
2. Owner session for browser calls, or the bearer AI token for service calls.
3. Mutations require a JSON body and `X-HQ-Request: 1`.
4. Responses are `no-store`.
5. Database or validation failures become a private `503`; details are not
   returned to the caller.

The session cookie is `hq_session`, HttpOnly, SameSite=Lax and scoped to `/api`.
The AI token is `HQ_AI_TOKEN`, a random value in `.env`, and is never sent to the
browser.

## Owner API

All routes below are under the configured origin and require an owner session
unless stated otherwise.

### Auth

| Method | Path | Notes |
| --- | --- | --- |
| `GET` | `/api/auth/state` | Session, owner, setup state |
| `POST` | `/api/auth/setup` | One-time setup; code expires after 15 minutes |
| `POST` | `/api/auth/login` | Username + password; throttled |
| `POST` | `/api/auth/activity` | Renew the rolling session |
| `POST` | `/api/auth/profile` | Display name, theme, locale, timezone |
| `POST` | `/api/auth/logout` | Revoke the current session |

### Endeavours and items

| Method | Path | Notes |
| --- | --- | --- |
| `GET` | `/api/endeavours` | List containers |
| `GET` | `/api/endeavours/{id}` | One container |
| `POST` | `/api/endeavours` | Create; General is protected |
| `PATCH` | `/api/endeavours/{id}` | Edit |
| `POST` | `/api/endeavours/{id}/archive` | Archive |
| `POST` | `/api/endeavours/{id}/restore` | Restore |
| `DELETE` | `/api/endeavours/{id}` | Permanent cascade delete |
| `GET` | `/api/endeavours/{id}/items` | Items in a container |
| `GET` | `/api/items` | List items |
| `GET` | `/api/items/{id}` | One item with parent, children and breadcrumb |
| `POST` | `/api/items` | Create with parent validation |
| `PATCH` | `/api/items/{id}` | Edit |
| `POST` | `/api/items/{id}/move` | Move to a valid parent |
| `POST` | `/api/items/{id}/archive` | Archive |
| `POST` | `/api/items/{id}/restore` | Restore |
| `POST` | `/api/items/{id}/checkin` | Commitment check-in for local today |
| `DELETE` | `/api/items/{id}/checkin` | Undo today's check-in |
| `POST` | `/api/items/{id}/links` | Link two items |
| `DELETE` | `/api/items/{id}/links/{target}` | Unlink |
| `DELETE` | `/api/items/{id}` | Permanent cascade delete |

### Notes

| Method | Path | Notes |
| --- | --- | --- |
| `GET` | `/api/notes` | Query: `endeavour_id`, `item_id`, `rollup`, `include_archived` |
| `GET` | `/api/notes/{id}` | Note detail with body and ETag |
| `POST` | `/api/notes` | Create in `Personal HQ/` |
| `PATCH` | `/api/notes/{id}` | Edit with `expected_etag`; no delete route |

Note IDs are path-safe slugs derived from the vault-relative path. The API
rejects traversal and keeps a maximum body size.

### Memory

| Method | Path | Notes |
| --- | --- | --- |
| `GET` | `/api/memories` | Open WebUI is the source of truth |
| `POST` | `/api/memories` | Add a memory |
| `PATCH` | `/api/memories/{id}` | Edit |
| `DELETE` | `/api/memories/{id}` | Delete |

If Open WebUI is unavailable, the endpoint returns a private `503` and the page
shows an unavailable state rather than an empty list.

Finance returns money as integer minor units plus decimal strings. The overview
combines manual entries and imported bank rows, but never copies one into the
other. CSV import is idempotent per `(user, account, provider_id)` and preserves
local categories, notes and exclusions on re-import. See
[Finance and Enable Banking](../finance-enable-banking.md).

### Reports and automation

| Method | Path | Notes |
| --- | --- | --- |
| `GET` | `/api/reports` | List up to 100 reports |
| `GET` | `/api/reports/{id}` | One report |
| `POST` | `/api/reports/daily` | Generate or replace today's daily briefing |
| `POST` | `/api/reports/weekly` | Generate or replace this week's review |
| `GET` | `/api/reports/failures` | Automation failures |
| `POST` | `/api/reports/failures/{id}/resolve` | Mark resolved |
| `POST` | `/api/automation/daily` | Service token; daily report |
| `POST` | `/api/automation/weekly` | Service token; weekly report |
| `POST` | `/api/automation/failures` | Service token; record an n8n failure |
| `POST` | `/api/automation/reminders` | Service token; send Telegram reminders |

### Finance and travel

| Method | Path | Notes |
| --- | --- | --- |
| `GET` | `/api/finance` | Entries, budgets and goals for the current month |
| `POST/PATCH/DELETE` | `/api/finance/entries[/{id}]` | Income, expense, saving |
| `POST/PATCH/DELETE` | `/api/finance/budgets[/{id}]` | Monthly category limits |
| `PUT` | `/api/finance/budgets/{id}/period` | Month allocation, carry, close |
| `GET/POST` | `/api/finance/accounts` | List or create accounts |
| `PATCH` | `/api/finance/accounts/{id}` | Edit an account |
| `GET` | `/api/finance/overview?month=` | Ledger and budget calculation |
| `GET` | `/api/finance/transactions?month=&limit=&offset=` | Combined ledger |
| `POST` | `/api/finance/transactions/import` | Idempotent statement import |
| `POST` | `/api/finance/transactions/import/analyze` | AI maps header names only |
| `PATCH` | `/api/finance/transactions/{id}/annotations` | Category, note, exclusion |
| `GET` | `/api/finance/connections` | Bank connection status |
| `GET` | `/api/finance/connections/meta` | Enable Banking application and countries |
| `GET` | `/api/finance/connections/aspsps?country=` | Available banks in a country |
| `POST` | `/api/finance/connections/start` | Create state and return consent URL |
| `GET` | `/api/finance/connections/callback` | Validate state and exchange the code |
| `POST` | `/api/finance/connections/{id}/sync` | Read balances and transactions |
| `DELETE` | `/api/finance/connections/{id}` | Revoke the provider session |
| `POST/PATCH/DELETE` | `/api/finance/goals[/{id}]` | Savings goals |
| `GET` | `/api/travel/trips` | List trips |
| `POST/PATCH/DELETE` | `/api/travel/trips[/{id}]` | Create, edit, delete |

### AI service API

These routes require `Authorization: Bearer $HQ_AI_TOKEN`. They are used by the
Open WebUI tool, n8n and the Telegram bot. They do not accept an owner session
alone.

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/ai/tree` | Full container/item tree; use sparingly |
| `GET` | `/api/ai/endeavours/{id}` | One container |
| `GET` | `/api/ai/items/{id}` | One item detail |
| `GET` | `/api/ai/search?q=` | Search active containers and items |
| `GET` | `/api/ai/due` | Tasks due today or overdue |
| `GET` | `/api/ai/week` | Commitments with counts and targets |
| `GET` | `/api/ai/focus` | Current focus |
| `POST` | `/api/ai/focus` | Set focus |
| `DELETE` | `/api/ai/focus` | Clear focus |
| `GET` | `/api/ai/notes?q=` | Search notes |
| `GET` | `/api/ai/notes/{id}` | Read one note |
| `POST` | `/api/ai/notes` | Create a note |
| `PATCH` | `/api/ai/notes/{id}` | Edit a note with ETag |
| `POST` | `/api/ai/endeavours` | Create a container |
| `PATCH` | `/api/ai/endeavours/{id}` | Edit a container |
| `POST` | `/api/ai/endeavours/{id}/archive` | Archive |
| `POST` | `/api/ai/endeavours/{id}/restore` | Restore |
| `POST` | `/api/ai/items` | Create an item |
| `PATCH` | `/api/ai/items/{id}` | Edit an item |
| `POST` | `/api/ai/items/{id}/move` | Move |
| `POST` | `/api/ai/items/{id}/archive` | Archive |
| `POST` | `/api/ai/items/{id}/restore` | Restore |
| `POST` | `/api/ai/items/{id}/checkin` | Check in |
| `DELETE` | `/api/ai/items/{id}/checkin` | Undo check-in |
| `POST` | `/api/ai/items/{id}/links` | Link |
| `DELETE` | `/api/ai/items/{id}/links/{target}` | Unlink |
| `GET` | `/api/ai/finance/overview?month=` | Read-only finance summary |
| `GET` | `/api/ai/finance/transactions?month=&query=` | Read-only transaction search |
| `GET/POST/PATCH` | `/api/ai/travel/trips[/{id}]` | Read and, after confirmation, change plans |
| `GET` | `/api/ai/reports?limit=` | Read recent reports |
| `POST` | `/api/ai/reports/{daily\|weekly}` | Generate a report after confirmation |
| `GET` | `/api/ai/playbooks` | Compact playbook index |
| `GET` | `/api/ai/playbooks/{name}` | One playbook body |
| `GET` | `/api/ai/usage` | OpenRouter spend against budget |
| `GET` | `/api/ai/chat-link` | Latest Open WebUI chat id |

The AI has **no** permanent-delete tool. Archive is the normal removal. Every
write is recorded in `ai_audit`. The tool cannot access the shell, repository,
Docker, the database password or the notes filesystem directly.

### Open WebUI tool contract

`integrations/openwebui/personal_hq_tools.py` exposes one Python method per
tool. The model sees the docstring as the tool description. The tool calls the
API with `HQ_AI_URL`, `HQ_AI_TOKEN` and `HQ_ORIGIN`.

Playbooks are progressive disclosure:

1. `list_playbooks()` returns `[{ name, title, description }]`.
2. `read_playbook(name)` returns the one matching body.

The index is cheap; the body is loaded only when needed. The assistant cannot
edit or create playbooks.

## Health and readiness

| Method | Path | Meaning |
| --- | --- | --- |
| `GET` | `/health` | Process is running |
| `GET` | `/ready` | Database is reachable, migrations applied, owner row and core tables exist |

Readiness returns `503` when the database or expected schema is unavailable.
`GET /api/status` on the web service returns the same readiness flag to the
browser without exposing the API port.

## Error shape

All JSON errors use:

```json
{ "detail": "A short, safe message." }
```

Common statuses:

| Status | Meaning |
| --- | --- |
| `401` | Missing or invalid AI token / owner session |
| `403` | Untrusted host, origin, CSRF header or non-JSON mutation |
| `404` | Unknown route, record or playbook |
| `409` | Name or record conflict |
| `413` | Request body over 320 KiB at the web proxy |
| `422` | Invalid fields |
| `503` | Database, vault, Open WebUI or provider unavailable |

The app never returns stack traces, credentials or SQL to the browser.
