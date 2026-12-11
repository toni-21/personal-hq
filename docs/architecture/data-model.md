# Data model

Personal HQ stores structured records in PostgreSQL and knowledge in a local
Markdown vault. The database is owner-scoped: every mutable table carries a
`user_id` that references the single `owner_account` row, and the API always
supplies `OWNER_ID = 1` after checking the session.

## Entity relationship map

```mermaid
erDiagram
  OWNER_ACCOUNT ||--o{ OWNER_SESSION : "has"
  OWNER_ACCOUNT ||--o{ ENDEAVOUR : "owns"
  OWNER_ACCOUNT ||--o{ FINANCE_ENTRY : "records"
  OWNER_ACCOUNT ||--o{ FINANCE_BUDGET : "sets"
  OWNER_ACCOUNT ||--o{ FINANCE_GOAL : "tracks"
  OWNER_ACCOUNT ||--o{ TRIP : "plans"
  OWNER_ACCOUNT ||--o{ REPORT : "owns"
  OWNER_ACCOUNT ||--o{ AUTOMATION_FAILURE : "records"
  OWNER_ACCOUNT ||--o{ AI_AUDIT : "audits"
  ENDEAVOUR ||--o{ ENDEAVOUR_ITEM : "contains"
  ENDEAVOUR_ITEM ||--o{ ENDEAVOUR_ITEM : "parents"
  ENDEAVOUR_ITEM ||--o{ COMMITMENT_CHECKIN : "checks in"
  ENDEAVOUR_ITEM ||--o{ ENDEAVOUR_LINK : "links from"
  ENDEAVOUR_ITEM ||--o{ ENDEAVOUR_LINK : "links to"
  OWNER_ACCOUNT {
    int id PK
    string username
    string password_hash
    string display_name
    string theme
    string locale
    string timezone
  }
  OWNER_SESSION {
    string digest PK
    timestamptz expires_at
  }
  ENDEAVOUR {
    uuid id PK
    int user_id FK
    string name
    text why
    string colour
    string review_cadence
    bool is_general
    timestamptz archived_at
  }
  ENDEAVOUR_ITEM {
    uuid id PK
    uuid endeavour_id FK
    uuid parent_item_id FK
    string kind
    string name
    string status
    int priority
    timestamptz due_at
    int times_per_week
    timestamptz completed_at
    timestamptz archived_at
  }
  COMMITMENT_CHECKIN {
    uuid id PK
    uuid endeavour_id FK
    date completed_on
  }
  ENDEAVOUR_LINK {
    uuid id PK
    uuid from_id FK
    uuid to_id FK
  }
  FINANCE_ENTRY {
    uuid id PK
    string kind
    numeric amount
    string category
    date occurred_on
  }
  FINANCE_BUDGET {
    uuid id PK
    string category
    numeric monthly_limit
  }
  FINANCE_GOAL {
    uuid id PK
    string name
    numeric target_amount
    numeric saved_amount
    date target_date
  }
  TRIP {
    uuid id PK
    string name
    string destination
    date start_date
    date end_date
    string status
  }
  REPORT {
    uuid id PK
    string kind
    string title
    text body
    text summary
    jsonb sources
    date period_start
    date period_end
    numeric cost_usd
  }
  AUTOMATION_FAILURE {
    uuid id PK
    string workflow
    text message
    timestamptz resolved_at
  }
  AI_AUDIT {
    uuid id PK
    string tool
    string node_type
    uuid node_id
    jsonb request
    string result_summary
    bool success
  }
```

`AI_FOCUS`, `TELEGRAM_MESSAGES`, `TELEGRAM_STATE` and `OWNER_ACCESS` are omitted
from the ER map for readability; they are described below.

## Tables

### Owner and access

| Table | Purpose | Important rules |
| --- | --- | --- |
| `owner_access` | Setup code, failed-attempt count, cooldown | Exactly one row, `id = 1`; setup digest and expiry only |
| `owner_account` | Username, Argon2id hash, display name, theme, locale, timezone | Exactly one row, `id = 1`; remaining fields are preferences |
| `owner_session` | Hashed session tokens | `digest` is the SHA-256 digest, never the raw token; `expires_at` is absolute |

The app revokes sessions on logout, password reset or account changes. There is
no idle timeout; the browser checks state on focus and periodically.

### Endeavours and work items

| Table | Purpose | Important rules |
| --- | --- | --- |
| `endeavours` | Flat life-area containers | `is_general` is unique per owner; General cannot be renamed, archived or deleted; colour is `#rrggbb` |
| `endeavour_items` | Goals, projects, milestones, tasks, commitments | `kind` is one of five values; parent matrix is validated in the API; a commitment needs `times_per_week` and cannot be `done` |
| `endeavour_links` | Undirected item links | Ordered pair `from_id < to_id`; unique pair; cascade on delete |
| `commitment_checkins` | One check-in per commitment per local day | Unique `(endeavour_id, completed_on)`; dates are owner-local |

Allowed parent matrix:

| Kind | Allowed parent |
| --- | --- |
| Goal | Endeavour |
| Project | Endeavour |
| Milestone | Goal or Project |
| Task | Endeavour, Goal, Project or Milestone |
| Commitment | Endeavour, Goal, Project or Milestone |

Tasks and Commitments cannot parent anything. Goals and Projects are peers and
cannot parent each other. A parent and child always share one Endeavour.

Archive is the normal removal. Permanent delete cascades to descendants and is
only available to the owner in the UI; the AI has no permanent-delete tool.

### Finance and travel

| Table | Purpose | Important rules |
| --- | --- | --- |
| `finance_entries` | Income, expense or saving | `amount > 0`; `kind` in `income`, `expense`, `saving`; dates are local days |
| `finance_budgets` | Monthly limit per category | One budget per case-insensitive category; limit > 0 |
| `finance_goals` | Savings target and progress | Target > 0; saved amount cannot be negative |
| `finance_accounts` | Manual or bank-linked account | Current/savings/credit; optional connection; holder, sort code and last four digits only |
| `finance_transactions` | Imported bank rows | Idempotent by `(user, account, provider_id)`; pending/booked; exact minor units |
| `finance_balances` | Bank balance snapshots | Booked/available/expected, kept separate |
| `finance_budget_periods` | Monthly allocation snapshot | Unique category/month; allocation and carry in minor units |
| `finance_connections` | Consent attempt/session state | Provider status, expiry, state hash, last sync/error |
| `finance_sync_jobs` | Sync audit | Counts, status, bounded error |
| `trips` | Trips and social plans | Kind `trip`/`social`; travellers, visa state, JSON document checklist and itinerary; dates optional |

Currency is GBP in the current UI. The data model stores amounts, not a currency
column; a multi-currency ledger would need a migration.

### Reports and automation

| Table | Purpose | Important rules |
| --- | --- | --- |
| `reports` | Daily briefings and weekly reviews | `kind` in `daily`, `weekly`; unique `(user_id, kind, period_start)`; body is deterministic Markdown; summary and token/cost fields are optional |
| `automation_failures` | n8n failure records | Workflow and message are required; `resolved_at` is nullable |

`reports.sources` is retained as an empty JSON array for compatibility. The
separate research feature and its `research_jobs` table were removed in
migration `0014`; research is now a note tag and a playbook, not a job queue.

Finance has two ledger sources: existing manual `finance_entries` and imported
`finance_transactions`. The canonical overview combines them without copying
either into the other. Imported bank facts and owner annotations stay separate,
so a re-import never overwrites a category, note or exclusion.

### AI and Telegram

| Table | Purpose | Important rules |
| --- | --- | --- |
| `ai_audit` | Write and refusal audit | Tool, request payload, result summary, success; note bodies are never stored |
| `ai_focus` | Current “Ask AI about this” target | Single row; `node_type` is `endeavour` or `item` |
| `telegram_messages` | Assistant conversation history | Role in `user`, `assistant`; capped in the bot query |
| `telegram_state` | Long-poll offset | Single row, `id = 1` |

### Notes (outside PostgreSQL)

Notes are `.md` files in `HQ_NOTES_DIR`. YAML frontmatter carries `title`,
`tags`, `endeavour_id` and `item_id`. The API derives an ETag from the file
contents so an edit made in Obsidian is not silently overwritten. Notes have no
database row and no delete endpoint. The vault is the source of truth.

## Roles and grants

- `hq_migrator` owns schema changes and reads all tables.
- `hq_app` is the runtime role. It receives only the grants each migration
  needs; the migration metadata table is **not** readable by the app.
- `n8n_user` owns the separate `n8n` database.
- PostgreSQL is on the internal `data` network and has no published port.
- Docker administrators can read container credentials. Protect the host and
  the Docker socket accordingly.

## Migrations

Alembic revisions live in `apps/api/migrations/versions/`.

| Revision | Change |
| --- | --- |
| `0001` | Protect migration metadata from the app role |
| `0002` | Owner account, access row and sessions |
| `0003`–`0006` | Endeavour/container split and work tree |
| `0007` | AI audit and focus |
| `0008`–`0009` | Reports, automation failures and report period |
| `0010` | Telegram messages and state |
| `0011` | Learning tables (removed later) |
| `0012` | Finance |
| `0013` | Trips |
| `0014` | Drop research/learning tables and the `research` report kind |
| `0015` | Bank-ready accounts, imported ledger, balances, budget periods, connections and sync jobs |
| `0016` | Finance account holder, sort code, last four digits and IBAN tail |
| `0017` | Trip kind, travellers, visa state, documents and itinerary |

Run `make test-db` to exercise a disposable upgrade, rollback, role isolation,
persistence and restore. Run `make backup` before applying a migration to real
data. Never delete the database volume to fix a connection error.
