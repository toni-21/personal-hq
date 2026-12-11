# Contributing

Personal HQ is a small, single-owner project. Contributions are welcome when
they keep that shape: clear boundaries, local-first defaults and no hidden
complexity.

## Before you start

- Read [Architecture](docs/architecture.md) and the relevant [decision](docs/decisions/).
- Open an issue for a behavioural change or a new dependency. Small fixes can go
  straight to a pull request.
- Do not include real personal data, notes, tokens or `.env` contents in an
  issue, test, screenshot or commit.

## Setup

```sh
make init-env
make up
make setup
make check
```

Use Python 3.12 and Node 22. Commit both lockfiles when dependencies change.
`make test-db` exercises a disposable project. `make smoke` needs a running
stack.

## What a good change looks like

- One purpose per commit and one reason per pull request.
- Tests for behaviour, not just coverage.
- Migrations are reversible and named with the next revision.
- The API stays owner-scoped; new tables need explicit grants.
- The browser never receives a service token or database password.
- The AI never gains a permanent-delete, shell or Docker tool.
- Docs, screenshots and examples use placeholder data only.
- UI changes keep keyboard access, visible focus, light/dark themes and the
  narrow-width layout.

## Verification

Run at least:

```sh
make check
make test-db
```

If the change touches the UI, the AI panel, notes or auth, run the browser proof:

```sh
QA=$(mktemp -d)
npm install --prefix "$QA" --ignore-scripts playwright-core@1.65.2 axe-core@4.14.1
NODE_PATH="$QA/node_modules" sh infra/scripts/test-owner.sh
```

If the change touches Compose, ports, origins or the VPS procedure, update
[Installation](docs/installation.md) or [VPS deployment](docs/vps-deployment.md)
and run `make smoke`.

## Secrets

Never commit a secret. If one is exposed, rotate it first, then clean history
and open a private security advisory. `.env` is ignored; `secrets/` is ignored
except its README. Reports of a leak should not include the value.

## Pull requests

- Describe the user-visible change, the verification you ran and any remaining
  limitation.
- Link the issue or decision when there is one.
- For a schema change, include the backup/restore evidence.
- For an AI change, include the context/token trade-off and why a prompt-only
  change was not enough.

## License

By contributing, you agree your contribution is licensed under the MIT License
in [LICENSE](LICENSE).
