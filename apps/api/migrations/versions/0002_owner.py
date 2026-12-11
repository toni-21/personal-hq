"""Single owner, local enrollment, throttling and revocable sessions."""

from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    for sql in [
        """CREATE TABLE owner_access (
            id integer PRIMARY KEY CHECK(id=1),
            setup_digest text, setup_expires_at timestamptz,
            failures integer NOT NULL DEFAULT 0, blocked_until timestamptz)""",
        "INSERT INTO owner_access(id) VALUES (1)",
        """CREATE TABLE owner_account (
            id integer PRIMARY KEY CHECK(id=1),
            username varchar(64) NOT NULL, password_hash text NOT NULL,
            display_name varchar(80) NOT NULL, theme text NOT NULL CHECK(theme IN ('dark','light')),
            locale text NOT NULL CHECK(locale IN ('en-GB','en-US')), timezone text NOT NULL)""",
        """CREATE TABLE owner_session (
            digest text PRIMARY KEY, expires_at timestamptz NOT NULL)""",
        "REVOKE ALL ON owner_access, owner_account, owner_session FROM PUBLIC, hq_app",
        "GRANT SELECT, UPDATE(setup_digest, setup_expires_at, failures, blocked_until) ON owner_access TO hq_app",
        "GRANT SELECT, INSERT, UPDATE(display_name, theme, locale, timezone) ON owner_account TO hq_app",
        "GRANT SELECT, INSERT, DELETE, UPDATE(expires_at) ON owner_session TO hq_app",
    ]:
        op.execute(sql)


def downgrade() -> None:
    for table in ("owner_session", "owner_account", "owner_access"):
        op.drop_table(table)
