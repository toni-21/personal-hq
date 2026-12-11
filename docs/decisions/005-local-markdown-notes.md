# 005 Local Markdown notes, not a cloud notes API

Notion is installed on the laptop, but it is cloud-hosted, token-based and proprietary. Making it the notes source would create a second source of truth behind an API and contradict the local-first, own-your-data direction.

Use a local Obsidian-compatible Markdown vault. Personal HQ mounts it read-only and indexes titles, excerpts, tags and modified times. The Notes page searches it and opens files through `obsidian://`. The nightly knowledge sync adds the notes to Open WebUI, so the AI can use them. Later, write-back creates normal Markdown files; the vault remains the source of truth.

No Obsidian plugin is required. The Local REST API plugin is optional only if live two-way editing is added later. Consequences: notes are portable and human-editable, the app owns no note content, and the AI sees notes through the same Markdown knowledge path as the rest of Personal HQ.

**Update · 8 December 2026.** Write-back shipped in the notes integration. The vault is now mounted writable, the app creates and edits notes with atomic writes and conflict-detecting ETags, and the AI can write notes through audited tools. The vault remains the source of truth and there is no note delete route or tool.
