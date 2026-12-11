# Automation

Automation is optional. The core app works without n8n or Telegram. When
enabled, every scheduled action calls the same owner-scoped API that the
browser uses, with the service bearer token instead of a session cookie.

## Schedule map

| When | Owner | Action |
| --- | --- | --- |
| 07:30 daily | n8n `hq-daily` | `POST /api/automation/daily` |
| Sunday 17:00 | n8n `hq-reminder` | `POST /api/automation/reminders` |
| Sunday 18:00 | n8n `hq-weekly` | `POST /api/automation/weekly` |
| On workflow error | n8n `hq-failure` | `POST /api/automation/failures` |
| 03:15 daily | launchd (macOS) | Encrypted database + notes backup |
| 03:45 daily | launchd (macOS) | Markdown export + Open WebUI knowledge sync |

The n8n schedules use the container time zone (`HQ_TIMEZONE`, default
`Europe/London`). The report logic uses the owner's profile time zone. Keep the
two aligned or the day boundary will surprise you.

## Daily and weekly reports

```mermaid
sequenceDiagram
  autonumber
  participant N as n8n
  participant A as FastAPI
  participant P as PostgreSQL
  participant O as OpenRouter
  participant S as Reports page
  N->>A: POST /api/automation/daily (Bearer token)
  A->>P: read due tasks, commitments, completions
  A->>P: upsert report for period
  A->>A: build deterministic Markdown
  A->>O: optional summary (10s timeout)
  O-->>A: summary or failure
  A->>P: update summary, cost and tokens if available
  A-->>N: report JSON
  S->>A: GET /api/reports
  A-->>S: list with body and summary
```

The deterministic body is saved **before** the model call. A missing
`OPENROUTER_API_KEY`, a timeout, a malformed response or a provider error
returns an empty summary and leaves the report intact. The unique
`(user_id, kind, period_start)` index makes repeated runs replace the same
period instead of creating duplicates.

Report contents:

- **Daily:** due and overdue tasks, this week's commitments, completed work in
  the last day.
- **Weekly:** completed work, commitment check-ins, items untouched for 14
  days, and open dated tasks.

There is no email, push or Telegram delivery of the report itself. The report
is visible in the app; the Telegram bot is a separate assistant and reminder
surface.

## Commitment reminder

The Sunday reminder reads active commitments for the owner and counts check-ins
from the current Monday–Sunday week. It sends one Telegram message listing only
commitments below target. If every commitment is met, it sends nothing.

The endpoint is idempotent from the owner's perspective, but it is a schedule,
not an exactly-once queue. Running it twice sends the same reminder twice. The
n8n workflow runs once per week.

## Telegram assistant

The API starts a long-polling task when both `HQ_TELEGRAM_BOT_TOKEN` and
`HQ_TELEGRAM_CHAT_ID` are set. It accepts messages only from that chat id,
stores the user and assistant turns in `telegram_messages`, and calls
OpenRouter with a small tool set.

The Telegram tool set is deliberately narrower than the Open WebUI tool set:
due tasks, this week, tree, search, one item, note search, create item, update
item, check-in and create note. The model gets four tool rounds, 900 completion
tokens and a 12-message history window. Tool results are capped at 12,000
characters.

Reminders are separate: n8n calls `/api/automation/reminders`, and the API sends
the message through the Bot API. Only the configured owner chat is accepted.

## n8n workflows

The importable workflows live in `workflows/n8n/`.

| File | Workflow id | Trigger | Purpose |
| --- | --- | --- | --- |
| `daily-briefing.json` | `hq-daily` | 07:30 daily | Daily report |
| `weekly-review.json` | `hq-weekly` | Sunday 18:00 | Weekly report |
| `commitment-reminder.json` | `hq-reminder` | Sunday 17:00 | Telegram reminder |
| `failure-alert.json` | `hq-failure` | Error Trigger | Record failures |

`failure-alert` is referenced by the other workflows as their error workflow.
Do **not** try to activate it. An Error Trigger has no normal start node, so
n8n rejects activation; it runs automatically when a referenced workflow fails.
Use **Execute Workflow** to send a test error to Personal HQ.

The HTTP nodes read `HQ_API_URL`, `HQ_WEB_ORIGIN` and `HQ_AI_TOKEN` from the n8n
container environment. They send the JSON mutation headers required by the
API. Keep n8n on loopback and finish its first-run owner setup at
`http://127.0.0.1:5678`.

## Backup and knowledge jobs

The macOS reference uses launchd, not n8n, for host-level work:

- `infra/scripts/backup-encrypted.sh` dumps PostgreSQL, includes `.env` and the
  notes vault, encrypts the bundle, and copies it to the configured off-device
  destination. The passphrase is in the login Keychain, never in the archive.
- `infra/scripts/update-knowledge.sh` runs the Markdown export and the Open WebUI
  knowledge sync. `knowledge/` is gitignored and contains private data.

These are host jobs because they need Docker access and host paths. Do not give
them to the AI or expose a generic command endpoint. On Linux, use a systemd
timer with the same scripts and a rootless Docker context where possible.

## Failure handling

| Failure | Behaviour |
| --- | --- |
| n8n HTTP call fails | n8n error workflow records `workflow` and `message` in `automation_failures` |
| Report summary fails | Deterministic report is kept; summary stays empty |
| Telegram is not configured | Startup does not start the bot; reminders return `503` |
| Open WebUI is down | Memory page shows unavailable; report generation is unaffected |
| Database is down | `/ready` and `/api/status` return `503`; no report is written |
| Notes vault is read-only | Notes can be read; create/edit returns `503` |

The Reports page lists automation failures and lets the owner resolve them.
Resolving a failure records the time; it does not retry the workflow.
