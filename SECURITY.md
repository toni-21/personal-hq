# Security policy

Personal HQ is a private, single-owner system. Please do not open a public issue
for a suspected vulnerability or a leaked credential.

## Reporting

Use GitHub's **private security advisory** for this repository. Include:

- The affected version or commit.
- The smallest reproduction you can share without real personal data.
- The impact you believe it has.
- Any mitigation you already applied.

Do not include live tokens, passwords, notes, database dumps or screenshots of
private data. If a secret has leaked, rotate it before reporting.

## Scope

In scope:

- Authentication, session handling and owner scoping.
- The Next.js proxy allowlist and CSRF/origin checks.
- Database role separation and migration grants.
- The AI service token and AI tool boundaries.
- Notes path traversal, ETag conflicts and file writes.
- Automation endpoints and the n8n/Telegram service token.
- Compose networking, published ports and secret handling.
- PWA/service-worker caching of private responses.

Out of scope:

- Vulnerabilities in Docker Desktop, Open WebUI, n8n, OpenRouter, Telegram or
  your operating system that are not caused by Personal HQ configuration.
- Physical access to an unlocked host.
- Denial of service from an attacker who already has local Docker access.
- Reports that require exposing the app publicly without the VPS hardening.

## Default posture

- All services bind to `127.0.0.1` unless changed deliberately.
- PostgreSQL is on an internal Docker network with no host port.
- The API is not exposed to the browser; only Next.js is.
- The AI token is a service credential, not a browser credential.
- The AI has no shell, Docker, repository or permanent-delete access.
- Responses containing private data use `Cache-Control: no-store`.

## Response

The maintainer will acknowledge a report, reproduce it, and agree a disclosure
window. Security fixes may be shipped without a public issue. Do not test against
a deployment that is not yours.
