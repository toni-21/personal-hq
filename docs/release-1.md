# Release 1 · Personal HQ foundation

7 December 2026 · updated 8 December 2026

Release 1 adds the owner account and preferences, flat Endeavour containers with their goal/project/milestone/task/commitment items, linked Obsidian notes, the Open WebUI AI workspace and the Atlas dashboard shell.

## What works

- **Owner access.** Local setup code, Argon2id passwords, rolling sessions, recovery, profile, theme, locale and time zone.
- **Endeavours.** Flat life-area containers carry goals, projects, milestones, tasks and weekly commitments under the allowed parent rules. General holds standalone items. Items can be created, edited, moved, archived, restored, linked and searched with ⌘K/Ctrl+K.
- **Notes.** Plain Markdown in an Obsidian-compatible vault at `HQ_NOTES_DIR`. Create and edit notes in the app or Obsidian, link them to an Endeavour or item, see parent roll-ups, search them with ⌘K and open them in Obsidian. New notes go under `Personal HQ/`; Obsidian edits are protected by a conflict check instead of being overwritten. There is no note delete route or tool.
- **AI workspace.** Open WebUI in a resizable side panel with the **Personal HQ** and **Personal HQ Deep** models, plus the manual **Economy**, **Balanced** and **Deep Work** presets. Token-scoped tools read the live hierarchy and, after confirmation, create or change Endeavours, items and notes. Every write is audited, focus can be set from a container or item, and the model has no shell, repository, Docker or delete access. A small, reviewed playbook library adds progressive disclosure for recurring workflows. The assistant can read Finance aggregates, create or edit Travel plans after confirmation, and generate Reports after confirmation. The panel header shows month-to-date OpenRouter spend against a £5 budget with 50/75/90 warnings; the OpenRouter key limit is the hard stop.
- **Memory.** A Memory page lists, searches, adds, edits and deletes what Open WebUI remembers. Open WebUI remains the memory store and extracts memories automatically; Personal HQ is the review surface. ⌘K includes memory results.
- **Reports.** A Reports page generates daily briefings and weekly reviews from live data and shows automation failures.
- **Automation.** A local n8n service runs daily briefing, weekly review, commitment reminders and failure workflows against the owner-scoped automation API.
- **Notes as knowledge.** Notes carries learning and research tags, freeform tags and Endeavour links, with filters for Learning, Research and Endeavour.
- **Finance.** A bank-ready ledger with manual entries, accounts, CSV statement import, pending/refund-aware budgets, category review, savings goals and a read-only Enable Banking sandbox adapter. Production UK consent is not enabled yet.
- **Life & Travel.** Trips and social plans with destination, dates, travellers, visa state, document checklists and day-by-day itineraries.
- **Installable app.** Personal HQ is a standalone PWA with its own Dock icon, service-worker shell and offline page.
- **Telegram.** When configured, the bot provides the Personal HQ assistant and end-of-week commitment reminders; setup is documented in operations.
- **Strict commitments.** A weekly target is required. Check-ins are today-only in the profile time zone; a missed Monday–Sunday week resets the streak. Paused commitments do not accept check-ins.
- **Overview.** Greeting and live clock, due and overdue tasks, this week's commitments, recently touched items, and daily task completions.
- **Atlas interface.** Blue-black-cornflower palette, Geist typography, ambient contour layer, quiet motion, light and dark themes, and a mobile drawer.
- **Security.** Owner scoping, trusted origins, CSRF header, JSON mutations and no-store private responses remain in place.

## Verification

- `make check`: API formatting, linting, strict typing and 127 tests; web formatting, typing and 78 tests; launcher, mode and n8n script tests.
- `make test-db`: migration 0014 round trip, role isolation, persistence and both restores.
- `npm run build`: production Next.js build.
- Browser proof on a disposable stack: setup, preferences, persistence across restarts, Endeavour creation, goal/task hierarchy, item move, commitment check-in, archive/restore, note creation from an item, parent grouping, editing, parent-chip navigation, ⌘K note search and Obsidian links, Memory page and unavailable state, Reports page and daily briefing, Notes filters, Finance, Life & Travel, PWA manifest/service worker, session renewal, logout, expiry and log redaction.
- Accessibility scans at 1440, 390 and 320 pixels in both themes reported no violations after reduced-motion settling.

## Limits

- Local single-owner development release. Keep services on loopback.
- The AI gateway, per-call usage ledger, per-category budgets, model routing, Personal HQ-owned memory, embeddings, citations in chat, optional uptime monitoring and VPS deployment remain later work.
- Encrypted backups run nightly to iCloud Drive; the Keychain passphrase must be saved in a password manager.
- Automated accessibility checks do not replace physical device or screen-reader testing.

## Next

Phase 5’s Telegram assistant and commitment reminders are in place; optional uptime monitoring and VPS deployment (documented, not executed) remain.
