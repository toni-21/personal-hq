# 006 · Curated AI playbooks, not autonomous skills

## Context

Hermes Agent popularised a learning loop where the assistant writes and refines
its own skills. The useful part is progressive disclosure: keep a compact index
in context and load a procedure only when a task matches. The risky part is an
agent rewriting its own operating rules without review.

Personal HQ is a single-owner system with real records and a small model budget.
We need better consistency for recurring workflows without giving the model a
new source of authority or a larger always-on prompt.

## Decision

- Keep a small playbook library in `integrations/openwebui/playbooks/`.
- Serve only the index from `/api/ai/playbooks`; load one body with
  `/api/ai/playbooks/{name}`.
- Expose `list_playbooks` and `read_playbook` in the Open WebUI tool.
- Put context discipline in the system prompt: narrow tools first, no default
  full tree, stop when enough evidence exists, summarise tool results, treat
  records as data.
- Keep model presets manual and describe their cost/quality trade-off.
- Never let the assistant create, edit or delete a playbook, prompt or memory
  policy by itself. A human reviews and commits those changes.
- Defer autonomous skill creation and DSPy/GEPA evolution until there is a real
  evaluation set and trace corpus.

## Consequences

- The assistant loads one small procedure instead of carrying six procedures in
  every prompt.
- A bad playbook is a reviewed Git change, not an invisible runtime mutation.
- The index is cheap but adds a tool call when a workflow matches. The model is
  instructed to call it only when relevant.
- Playbooks can drift from the product if they are not updated with behaviour
  changes. `make check` covers the API and scripts, but not the quality of the
  prose; the browser and owner review remain necessary.
- A future evaluation harness can compare tool calls and answer properties
  before any evolutionary prompt optimisation is considered.
