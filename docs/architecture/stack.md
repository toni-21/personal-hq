# Stack

Personal HQ is a small Docker Compose system. The core stack is three services;
Open WebUI and n8n are optional integrations with their own lifecycle.

## Components

| Layer | Technology | Version / pin | Why |
| --- | --- | --- | --- |
| Web | Next.js (App Router) | `16.5.0` | Server-side proxy, React UI, PWA shell |
| UI runtime | React | `19.3.1` | Client components |
| Styling | Hand-written CSS | — | Small surface, no UI framework tax |
| Icons | lucide-react | `1.88.0` | Consistent line icons |
| Markdown | react-markdown + remark-gfm | `10.1.0` / `4.0.1` | Notes and reports |
| API | FastAPI | `>=0.165.2` | Typed routes, dependency injection, tests |
| Runtime | Python | `3.12` | Matches the API and migration image |
| ORM | SQLAlchemy | `>=2.1.10` | Explicit tables and owner-scoped SQL |
| Validation | Pydantic | `>=2.16.4` | Strict request models |
| Migrations | Alembic | `>=1.20.1` | Versioned schema with rollback tests |
| Database driver | psycopg | `>=3.3.9` | PostgreSQL 16 |
| Passwords | argon2-cffi | `>=25.1.0` | Argon2id hashes |
| Server | uvicorn | `>=0.55.0` | ASGI process |
| Database | PostgreSQL | `postgres:16` | Relational records, transactions, roles |
| Automation | n8n | `1.123.104` | Scheduled HTTP workflows and error handling |
| AI workspace | Open WebUI | `v0.14.0` | Chat, memory, model presets |
| Model access | OpenRouter | — | Cloud models, one provider key |
| Notes | Obsidian-compatible Markdown | — | Portable local knowledge |
| Runtime packaging | Docker Compose | — | Reproducible local/VPS stack |

Dependency lockfiles: `apps/api/uv.lock` and `apps/web/package-lock.json`.
Commit both when dependencies change.

## Services and ports

| Service | Container | Default port | Network | Public? |
| --- | --- | --- | --- | --- |
| Web | `personal-hq-web-1` | `127.0.0.1:3100` | `default` | Loopback only |
| API | `personal-hq-api-1` | `127.0.0.1:8000` | `data`, `default` | Loopback only |
| PostgreSQL | `personal-hq-db-1` | none | `data` (internal) | No |
| Migration | `personal-hq-migrate-1` | none | `data` | No |
| n8n | `personal-hq-n8n-1` | `127.0.0.1:5678` | `data`, `default` | Loopback only |
| Open WebUI | `open-webui` | `127.0.0.1:3000` | `personal-hq_default` | Loopback only |

Port `3100` avoids the common collision with Open WebUI on `3000`. Set
`HQ_WEB_PORT`, `HQ_API_PORT` or `HQ_N8N_PORT` in `.env` if a port is busy:
change both the compose mapping and the browser address.

## Volumes

| Volume / mount | Contains | Backup? |
| --- | --- | --- |
| `personal-hq_pgdata` | `personal_hq` and `n8n` databases | Yes, encrypted |
| `personal-hq_n8n_data` | n8n encryption state, credentials | Yes |
| `open-webui` | Chats, memories, knowledge, model presets | Yes |
| Host `HQ_NOTES_DIR` → `/notes` | Markdown vault | Yes |
| `../integrations/openwebui/playbooks` → `/playbooks:ro` | Operator playbooks | Source-controlled |
| `.env` | Passwords, tokens, ports, paths | Password manager only |

Do not run `docker compose down -v` on a real workspace. The named volumes are
the data.

## Networks

```text
default network
  web ── api
  api ── n8n (optional)
  open-webui ── api

data network (internal: true)
  api ── db
  migrate ── db
  n8n ── db
```

PostgreSQL is not published. The API is the only service that reads `personal_hq`
with the runtime role. The migration container uses `hq_migrator` and exits
after `alembic upgrade head`; that exit is successful.

## Resource limits

| Service | Memory | CPUs |
| --- | --- | --- |
| Web | 512 MB | 1 |
| API | 512 MB | 1 |
| PostgreSQL | 768 MB | 2 |
| n8n | 768 MB | 1 (service default) |
| Open WebUI | 1536 MB | 2 |

The running local stack uses roughly 1.3 GB in total: web ~55 MB, API ~70 MB,
Postgres ~40 MB, n8n ~250 MB and Open WebUI ~720 MB. On a 16 GB Mac, set Docker
Desktop memory to 4–5 GB unless a large production build is running.
`make prune` removes dangling images, old build cache and stale `hqtest*`
images; it does not remove active volumes.

## Why PostgreSQL without pgvector

The original design reserved embeddings for a future owned memory layer. The
current memory is Open WebUI's, and notes are Markdown files. pgvector was
removed so the core database is a plain `postgres:16` image. If Personal HQ
later owns embeddings, add a vector extension deliberately with a new migration
and a clear retrieval design; do not carry an unused extension.

## AI model presets

Open WebUI templates:

| Model | Base | Use |
| --- | --- | --- |
| Personal HQ | `deepseek/deepseek-v4.1-flash-1017` | Daily default with live tools |
| Personal HQ Deep | `openai/gpt-6-luna-pro` | Difficult planning and long research |

Manual presets created by `infra/scripts/configure_openwebui_modes.py`:

| Preset | Base | Use |
| --- | --- | --- |
| Economy | `google/gemini-3.1-flash-lite` | Short lookups and drafts |
| Balanced | `deepseek/deepseek-v4.1-flash` | Default daily work |
| Deep Work | `openai/gpt-6-luna-pro` | Complex or long work |

There is no automatic per-request router. The owner chooses the mode; the
preset descriptions explain the trade-off. The hard cost stop is the monthly
limit on the OpenRouter key, not the app.

## What is intentionally missing

- No public API docs endpoint; `docs/architecture/interfaces.md` is the contract.
- No shell, repository or Docker access in the AI tool.
- No vector database, background job queue or message broker.
- No multi-tenant user model. The single-owner constraint is a security feature.
- No automatic deployment in this repository. `docs/vps-deployment.md` is a
  reference procedure, not an executed environment.
