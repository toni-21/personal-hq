# Open WebUI integration

Open WebUI is the AI workspace. Personal HQ runs it on loopback at
`http://127.0.0.1:3000`; the dashboard loads it in the right-hand panel.

## Start it

Start the core stack first so the `personal-hq_default` network exists:

```sh
make openwebui
```

The sample Compose file is
[`docker-compose.yml`](docker-compose.yml). It joins the Personal HQ network,
uses the named `open-webui` volume and reads `HQ_AI_TOKEN` from `.env`. If you
already run Open WebUI elsewhere, keep your deployment and make sure it can
reach `http://api:8000` with the same token.

## Networks and tokens

Open WebUI joins the `personal-hq_default` Docker network, so the tool can call
`http://api:8000` without exposing the API. The container needs:

```dotenv
HQ_AI_URL=http://api:8000
HQ_AI_TOKEN=<the same value as HQ_AI_TOKEN in Personal HQ .env>
HQ_WEB_ORIGIN=http://localhost:3100
```

The token is the only AI credential. Never commit it or paste it into a chat.
The tool sends `Origin`, `Content-Type: application/json` and
`X-HQ-Request: 1` to satisfy the mutation guard.

For a remote deployment, bake the public AI URL into the web build:

```dotenv
NEXT_PUBLIC_HQ_AI_URL=https://ai.example.com
```

Then rebuild the web image (`make up`). Leave it empty for local loopback.

## Tools

1. Open WebUI → Workspace → Tools → New Tool.
2. Paste [`personal_hq_tools.py`](personal_hq_tools.py) and save.
3. Open the tool's Valves and confirm `HQ_AI_URL`, `HQ_AI_TOKEN` and
   `HQ_WEB_ORIGIN`.
4. Remove any old `open-terminal` tool server. The privileged terminal is
   intentionally gone.

The tool exposes live reads, confirmed writes, `list_playbooks`,
`read_playbook`, read-only finance tools, travel plan tools and report
generation. It has no database, filesystem or shell access.

## Models

The two base models are:

- **Personal HQ** — base `deepseek/deepseek-v4.1-flash-1017`, daily default.
- **Personal HQ Deep** — base `openai/gpt-6-luna-pro`, difficult planning and
  long research.

Use [`personal_hq_prompt.md`](personal_hq_prompt.md) as the system prompt for
both, attach the Personal HQ tool, and keep the same settings. The prompt
includes the context discipline and playbook rules; do not add a second
competing system prompt.

### Mode presets

`infra/scripts/configure_openwebui_modes.py` creates three presets from those
templates:

- **Economy** — `hq-economy`, base `google/gemini-3.1-flash-lite`
- **Balanced** — `hq-balanced`, base `deepseek/deepseek-v4.1-flash`
- **Deep Work** — `hq-deep`, base `openai/gpt-6-luna-pro`

Run `python3 infra/scripts/configure_openwebui_modes.py` (add `--dry-run` to
preview). It needs `OPEN_WEBUI_API_KEY` in `.env`, creates only missing presets,
and never overwrites an existing model. Each preset has a description that
states its cost/latency trade-off. The modes are manual picks in the model
menu; there is no automatic task routing.

## Playbooks

`playbooks/` contains short, human-reviewed procedures:

- `daily-review`
- `weekly-review`
- `plan-an-endeavour`
- `research-to-notes`
- `finance-check`
- `trip-planning`

The API serves the index at `GET /api/ai/playbooks` and one body at
`GET /api/ai/playbooks/{name}`. The assistant calls `list_playbooks` first and
loads only the matching body. Edit a playbook in the repo, review the diff, run
`make check`, and restart the API. The AI cannot edit or create playbooks.

This is the Personal HQ adaptation of progressive-disclosure agent skills. See
[`docs/architecture/ai-context.md`](../../docs/architecture/ai-context.md).

## Knowledge and memory

`infra/scripts/export-knowledge.py` writes the current snapshots and weekly
reviews. `infra/scripts/sync-knowledge.py` updates the **Personal HQ** knowledge
base in Open WebUI by filename. The host scripts use:

```dotenv
OPEN_WEBUI_PUBLIC_URL=http://127.0.0.1:3000
OPEN_WEBUI_API_KEY=<created in Open WebUI Settings → Account → API Keys>
```

Current snapshots are replaced by stable document id. Weekly reviews are kept
for 52 weeks. The live tools remain authoritative if the sync fails.

The Memory page reads and writes Open WebUI memories through the server-side
API. Open WebUI is the memory store; Personal HQ does not keep a second copy.
