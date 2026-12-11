# Release 0 · Local foundation

5 December 2026

Run `make up` and open [Personal HQ](http://localhost:3100). On a new checkout run `make init-env` first. Stop with `make down`. See the [operations guide](operations.md) for recovery and repeatable checks.

## Verification

- The dashboard, FastAPI and PostgreSQL communicate locally. Health and readiness have separate endpoints.
- The database tests exercise migration upgrade, rollback, restricted roles, persistence and restoration of both databases.
- The release rehearsal uses a fresh source copy, independent credentials, a new volume and alternate loopback ports. It checks startup, container recreation and recovery after a simulated database outage. Docker build caches can be reused.
- Browser checks exercise keyboard search, focus return, navigation, both themes and widths of 320, 390 and 1440 pixels. The review identified inconsistent accessible names on search and calendar controls. After correction, the automated scans reported no violations on the tested screens.
- Security checks cover loopback bindings, the private database, credential file permissions and accidental inclusion of current database passwords in source files, recent logs or the web container environment. The npm production audit reported no known vulnerabilities.

## Limits

This is a single-machine development release. Anyone with local access can reach the unauthenticated interface. Do not expose it publicly. Backups are manual and unencrypted locally. Off-device scheduling is pending. The browser checks are automated Chrome tests, without physical device or screen-reader testing. They do not establish accessibility compliance. The security checks are limited in scope.

Python tests pass with a Starlette warning about the test client's HTTP dependency. The dashboard shows planned sections until their data features are implemented.

## Next milestone

Release 1 starts with owner authentication, profile and preferences before adding personal records.
