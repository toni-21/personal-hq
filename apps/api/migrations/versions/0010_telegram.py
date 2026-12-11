"""Telegram messages, update offset and reminders."""

from alembic import op

revision = "0010"
down_revision = "0009"


def upgrade() -> None:
    for sql in [
        """CREATE TABLE telegram_messages (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            chat_id bigint NOT NULL,
            role varchar(16) NOT NULL,
            content text NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT telegram_messages_role_check CHECK (
                role IN ('user','assistant')))""",
        """CREATE INDEX telegram_messages_chat_idx
        ON telegram_messages (chat_id, created_at)""",
        """CREATE TABLE telegram_state (
            id integer PRIMARY KEY CHECK (id = 1),
            update_id bigint NOT NULL DEFAULT 0)""",
        "GRANT SELECT, INSERT, UPDATE, DELETE ON telegram_messages, telegram_state TO hq_app",
    ]:
        op.execute(sql)


def downgrade() -> None:
    for table in ("telegram_state", "telegram_messages"):
        op.drop_table(table)
