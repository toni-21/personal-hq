# n8n workflows

Import all four with `make n8n-import` (n8n must be running), then activate them in the n8n UI. Running the import again creates duplicates; delete the old Personal HQ workflows first or use the current ones.

- `daily-briefing` — 07:30 daily, calls `POST /api/automation/daily`.
- `weekly-review` — Sunday 18:00, calls `POST /api/automation/weekly`.
- `commitment-reminder` — Sunday 17:00, calls `POST /api/automation/reminders` for commitments still short of their weekly target.
- `failure-alert` — Error Trigger, records the workflow and message via `POST /api/automation/failures`. The daily, weekly and reminder workflows reference its stable id `hq-failure` in `settings.errorWorkflow`. Do **not** try to activate the failure workflow: an Error Trigger has no normal start node, so n8n rejects activation. It runs automatically when a referenced workflow fails. Use **Execute Workflow** to send its example error to Personal HQ for a manual test.

The HTTP nodes read `HQ_API_URL` and `HQ_AI_TOKEN` from the container environment. Keep n8n on loopback and finish its first-run owner setup at http://127.0.0.1:5678.
